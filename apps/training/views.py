import random
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

from . import catalog, validators
from .integrations.rewards import prepare_reward_intents
from .integrations.team5_bridge import ensure_delivery, settle_delivery
from .catalog import CatalogError
from .integrations.config import IntegrationConfigurationError
from .integrations.membership import get_membership_for_training
from .provided_games import (
    GAME_FILES,
    ProvidedGameError,
    ProvidedGameRequestError,
    get_random_challenge,
    list_games,
    validate_answer,
)
from .models import (
    AccessLevel,
    DAILY_LIMITS,
    XP_REWARDS,
    DailyCycle,
    DailyExerciseProgress,
    Exercise,
    SkillProgress,
    TrainingAttempt,
    TrainingStreak,
    UserTrainingProfile,
)


class TrainingConfigurationError(Exception):
    pass


def get_effective_access_level(profile, now=None):
    # Adaptador local sustituible; Equipo 0/Core conserva la fuente oficial.
    try:
        return get_membership_for_training(profile.user, now=now)
    except IntegrationConfigurationError:
        # Fallo cerrado: configuración inválida nunca eleva privilegios.
        return AccessLevel.FREE


def ensure_cycle_selection(cycle):
    if cycle.selected_exercises.exists():
        return

    active_exercises = Exercise.objects.filter(active=True)
    if cycle.effective_access_level == AccessLevel.FREE:
        free_exercises = list(active_exercises.filter(number__gte=1, number__lte=6))
        if len(free_exercises) < DAILY_LIMITS[AccessLevel.FREE]:
            raise TrainingConfigurationError(
                'El catálogo necesita al menos tres juegos activos numerados del 1 al 6.'
            )
        selected = random.sample(free_exercises, DAILY_LIMITS[AccessLevel.FREE])
    else:
        selected = list(active_exercises.order_by('number'))
        if len(selected) != 10 or [exercise.number for exercise in selected] != list(range(1, 11)):
            raise TrainingConfigurationError(
                'El catálogo debe contener los diez juegos activos numerados del 1 al 10.'
            )

    cycle.selected_exercises.set(selected)
    cycle.daily_limit = len(selected)
    cycle.save(update_fields=['daily_limit'])


def count_completed_published_exercises(cycle, cycle_date):
    completed_progress = DailyExerciseProgress.objects.filter(
        cycle=cycle,
        completed=True,
        exercise__in=cycle.selected_exercises.all(),
    ).select_related('exercise')
    month = cycle_date.replace(day=1)
    completed_count = 0
    for progress in completed_progress:
        _, variant = catalog.get_or_assign_monthly_variant(
            cycle.user, progress.exercise, month
        )
        if variant is not None and variant.get('content_status') == 'published':
            completed_count += 1
    return completed_count


@transaction.atomic
def get_or_create_daily_cycle(user, cycle_date):
    profile, _ = UserTrainingProfile.objects.get_or_create(user=user)
    access_level = get_effective_access_level(profile)
    from apps.integrations.xp_destination import capture_xp_destination
    cycle, _ = DailyCycle.objects.get_or_create(
        user=user,
        cycle_date=cycle_date,
        defaults={
            'xp_destination': lambda: capture_xp_destination(user),
            'effective_access_level': access_level,
            'daily_limit': DAILY_LIMITS[access_level],
        },
    )
    cycle = DailyCycle.objects.select_for_update().get(pk=cycle.pk)
    if (
        cycle.effective_access_level == AccessLevel.ALUMNO_PLUS_TEMPORAL
        and access_level == AccessLevel.FREE
    ):
        cycle.effective_access_level = AccessLevel.FREE
        cycle.selected_exercises.clear()
        cycle.daily_limit = DAILY_LIMITS[AccessLevel.FREE]
        cycle.save(update_fields=['effective_access_level', 'daily_limit'])
    ensure_cycle_selection(cycle)
    cycle.completed_count = count_completed_published_exercises(cycle, cycle_date)
    cycle.save(update_fields=['completed_count'])
    return cycle


def exercise_state(cycle, exercise):
    if not cycle.selected_exercises.filter(pk=exercise.pk).exists():
        return 'NOT_ACCESSIBLE_BY_LEVEL'

    progress = DailyExerciseProgress.objects.filter(cycle=cycle, exercise=exercise).first()
    if progress and progress.completed:
        return 'COMPLETED_TODAY'
    return 'AVAILABLE'


def public_variant_content(content):
    if content is None:
        return None
    public_content = {
        key: value
        for key, value in content.items()
        if key not in {
            'expected_order',
            'expected_bug_id',
            'expected_connections',
            'explanation',
            'error_explanation',
        }
    }
    if isinstance(public_content.get('steps'), list):
        steps = list(public_content['steps'])
        random.shuffle(steps)
        if len(steps) > 1 and [step['id'] for step in steps] == content.get('expected_order'):
            steps.reverse()
        public_content['steps'] = steps
    return public_content


def update_streak_after_daily_completion(user, cycle, cycle_date):
    if cycle.streak_processed or cycle.completed_count < cycle.daily_limit:
        return

    streak, _ = TrainingStreak.objects.select_for_update().get_or_create(user=user)
    if streak.last_completion_date == cycle_date:
        cycle.streak_processed = True
        cycle.save(update_fields=['streak_processed'])
        return

    if streak.last_completion_date == cycle_date - timedelta(days=1):
        streak.current_streak += 1
    else:
        streak.current_streak = 1
    streak.last_completion_date = cycle_date
    streak.save(update_fields=['current_streak', 'last_completion_date'])
    cycle.streak_processed = True
    cycle.save(update_fields=['streak_processed'])


class TrainingOverviewView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not Exercise.objects.filter(active=True).exists():
            return Response({'error': 'training_not_published', 'message': 'Training todavía no tiene ejercicios publicados. Vuelve más adelante.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        cycle_date = timezone.localdate()
        try:
            cycle = get_or_create_daily_cycle(request.user, cycle_date)
            exercises = []
            selected_ids = set(cycle.selected_exercises.values_list('id', flat=True))
            for exercise in Exercise.objects.filter(active=True):
                state = exercise_state(cycle, exercise)
                content = None
                if exercise.id in selected_ids:
                    assignment, variant = catalog.get_or_assign_monthly_variant(
                        request.user, exercise, cycle_date.replace(day=1)
                    )
                    content = public_variant_content(variant)
                exercises.append({
                    'number': exercise.number,
                    'name': exercise.logical_name,
                    'type': exercise.exercise_type,
                    'difficulty': exercise.difficulty,
                    'skill': exercise.skill,
                    'state': state if content is not None or state == 'NOT_ACCESSIBLE_BY_LEVEL' else 'CONTENT_PENDING',
                    'content_status': variant.get('content_status') if content is not None else None,
                    'content_version': variant.get('content_version') if content is not None else None,
                    'content': content,
                })
        except TrainingConfigurationError as exc:
            return Response(
                {'error': 'training_catalog_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except CatalogError as exc:
            return Response(
                {'error': 'training_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        from apps.duckies.avatar import avatar_for_user
        return Response({
            'avatar': avatar_for_user(request.user),
            'access_level': cycle.effective_access_level,
            'daily_limit': cycle.daily_limit,
            'cycle_date': cycle_date,
            'completed_count': cycle.completed_count,
            'xp_per_completed_game': XP_REWARDS[cycle.effective_access_level],
            'xp_grant_status': 'settled_per_attempt',
            'rewards_status': 'Consulta el estado de liquidación; Core no es necesario para la demo',
            'exercises': exercises,
        })


class ProvidedGamesView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            return Response({'games': list_games()})
        except ProvidedGameError as exc:
            return Response(
                {'error': 'practice_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class ProvidedGameChallengeView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, game_id, level):
        if game_id not in GAME_FILES:
            return Response(
                {'error': 'invalid_request', 'message': 'Juego de práctica no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            return Response(get_random_challenge(game_id, level))
        except ProvidedGameRequestError as exc:
            return Response(
                {'error': 'invalid_request', 'message': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ProvidedGameError as exc:
            return Response(
                {'error': 'practice_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def post(self, request, game_id, level):
        if game_id not in GAME_FILES:
            return Response(
                {'error': 'invalid_request', 'message': 'Juego de práctica no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not isinstance(request.data, dict):
            return Response(
                {'error': 'invalid_request', 'message': 'El cuerpo debe ser un objeto JSON.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = validate_answer(
                game_id,
                request.data.get('exercise_id'),
                request.data.get('answer'),
                level,
            )
            return Response(result)
        except ProvidedGameRequestError as exc:
            return Response(
                {'error': 'invalid_request', 'message': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ProvidedGameError as exc:
            return Response(
                {'error': 'practice_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class ExerciseStartView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, exercise_number):
        from apps.integrations.xp_destination import capture_xp_destination
        exercise = Exercise.objects.filter(number=exercise_number, active=True).first()
        if exercise is None:
            return Response({'error': 'exercise_not_found'}, status=404)
        try:
            cycle = get_or_create_daily_cycle(request.user, timezone.localdate())
            if exercise_state(cycle, exercise) != 'AVAILABLE':
                return Response({'error': 'exercise_not_available'}, status=409)
            assignment, variant = catalog.get_or_assign_monthly_variant(
                request.user, exercise, cycle.cycle_date.replace(day=1))
        except (TrainingConfigurationError, CatalogError):
            return Response({'error': 'training_unavailable'}, status=503)
        if assignment is None or variant is None:
            return Response({'error': 'educational_content_pending'}, status=409)
        progress, _ = DailyExerciseProgress.objects.select_for_update().get_or_create(cycle=cycle, exercise=exercise)
        if progress.xp_destination is None:
            # Never reinterpret exercises with earlier attempts.
            if TrainingAttempt.objects.filter(cycle=cycle, exercise=exercise).exists():
                return Response({'error': 'legacy_exercise'}, status=409)
            destination = capture_xp_destination(request.user)
            if destination is None:
                return Response({'error': 'player_not_initialized'}, status=409)
            progress.xp_destination = destination
            progress.save(update_fields=['xp_destination'])
        return Response({'xp_destination': progress.xp_destination})


class ExerciseSubmitView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, exercise_number):
        answer_data = request.data.get('answer')
        if not isinstance(answer_data, dict) or not answer_data:
            return Response({
                'error': 'invalid_request',
                'message': "El campo 'answer' debe ser un objeto JSON no vacío.",
            }, status=status.HTTP_400_BAD_REQUEST)

        exercise = Exercise.objects.filter(number=exercise_number, active=True).first()
        if not exercise:
            return Response(
                {'error': 'invalid_request', 'message': 'Ejercicio no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        cycle_date = timezone.localdate()
        try:
            cycle = get_or_create_daily_cycle(request.user, cycle_date)
        except TrainingConfigurationError as exc:
            return Response(
                {'error': 'training_catalog_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except CatalogError as exc:
            return Response(
                {'error': 'training_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        state = exercise_state(cycle, exercise)
        if state == 'NOT_ACCESSIBLE_BY_LEVEL':
            return Response(
                {'error': 'exercise_not_accessible', 'message': 'Este juego no forma parte de tu selección diaria.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        progress, _ = DailyExerciseProgress.objects.select_for_update().get_or_create(
            cycle=cycle, exercise=exercise
        )
        current_attempts = TrainingAttempt.objects.filter(
            user=request.user, exercise=exercise, cycle=cycle
        ).count()
        if current_attempts >= 5:
            return Response({
                'error': 'attempt_limit_reached',
                'message': 'Has alcanzado el límite de 5 intentos para este juego hoy.',
            }, status=status.HTTP_409_CONFLICT)

        try:
            assignment, variant_data = catalog.get_or_assign_monthly_variant(
                request.user, exercise, cycle_date.replace(day=1)
            )
        except CatalogError as exc:
            return Response(
                {'error': 'training_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if assignment is None or variant_data is None:
            return Response({
                'error': 'educational_content_pending',
                'message': 'El contenido educativo de este juego está pendiente de validación.',
            }, status=status.HTTP_409_CONFLICT)

        if exercise.exercise_type == 'ORDER_ALGORITHM':
            is_correct, explanation = validators.validate_sorting(variant_data, answer_data)
        elif exercise.exercise_type == 'FIND_ERROR':
            is_correct, explanation = validators.validate_bug_finding(variant_data, answer_data)
        elif exercise.exercise_type == 'CONNECT_NETWORK':
            is_correct, explanation = validators.validate_networking(variant_data, answer_data)
        else:
            return Response(
                {'error': 'invalid_exercise_type', 'message': 'Tipo de juego desconocido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        attempt_number = current_attempts + 1
        attempt = TrainingAttempt.objects.create(
            user=request.user,
            exercise=exercise,
            cycle=cycle,
            answer_payload=answer_data,
            is_correct=is_correct,
            error_explanation=explanation,
            variant_reference=assignment.variant_key,
            attempt_number=attempt_number,
            xp_destination=progress.xp_destination,
        )

        first_completion = is_correct and not progress.completed
        if first_completion:
            progress.completed = True
            progress.completed_at = timezone.now()
            progress.save(update_fields=['completed', 'completed_at'])
            cycle.completed_count = count_completed_published_exercises(cycle, cycle_date)
            cycle.save(update_fields=['completed_count'])
            skill_progress, _ = SkillProgress.objects.get_or_create(
                user=request.user, skill=exercise.skill
            )
            SkillProgress.objects.filter(pk=skill_progress.pk).update(
                successful_completions=F('successful_completions') + 1
            )
            update_streak_after_daily_completion(request.user, cycle, cycle_date)

        reward_intents = prepare_reward_intents(
            user_id=request.user.pk, cycle_date=cycle_date, exercise_number=exercise.number,
            attempt_number=attempt_number, is_correct=is_correct, first_completion=first_completion,
            xp_amount=XP_REWARDS[cycle.effective_access_level],
        )
        delivery = ensure_delivery(attempt, first_completion=first_completion)
        delivery = settle_delivery(delivery.pk)
        response_data = {
            'attempt_id': attempt.pk,
            'reward_delivery_id': delivery.pk,
            'reward_delivery_status': delivery.status,
            'success': True,
            'correct': is_correct,
            'attempt_number': attempt_number,
            'attempts_remaining': 5 - attempt_number,
            'completed': progress.completed,
            'xp_per_completed_game': XP_REWARDS[cycle.effective_access_level],
            'xp_granted': delivery.status in ('APPLIED','PENDING_BANK','REVIEW') and delivery.xp_amount > 0,
            'xp_grant_status': 'applied' if delivery.status in ('PENDING_BANK', 'REVIEW') else delivery.status.lower(),
            'ducky_coins_granted': delivery.status == 'APPLIED' and delivery.coin_amount > 0,
            'reward_intents': reward_intents,
            'rewards_status': 'Consulta el estado de liquidación; Core no es necesario para la demo',
        }
        if not is_correct:
            response_data['explanation'] = explanation
        else:
            response_data['solution_explanation'] = variant_data.get('explanation', '')
        return Response(response_data, status=status.HTTP_200_OK)


class TrainingProgressView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        cycle_date = timezone.localdate()
        try:
            cycle = get_or_create_daily_cycle(request.user, cycle_date)
        except TrainingConfigurationError as exc:
            return Response(
                {'error': 'training_catalog_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except CatalogError as exc:
            return Response(
                {'error': 'training_content_unavailable', 'message': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        streak = TrainingStreak.objects.filter(user=request.user).first()
        current_streak = streak.current_streak if streak else 0
        if streak and streak.last_completion_date and streak.last_completion_date < cycle_date - timedelta(days=1):
            current_streak = 0

        skills = SkillProgress.objects.filter(user=request.user).order_by('skill')
        completed_count = cycle.completed_count
        return Response({
            'cycle_date': cycle_date,
            'daily_limit': cycle.daily_limit,
            'completed_count': completed_count,
            'remaining_count': max(cycle.daily_limit - completed_count, 0),
            'xp_per_completed_game': XP_REWARDS[cycle.effective_access_level],
            'xp_grant_status': 'settled_per_attempt',
            'streak': {
                'current': current_streak,
                'last_completed_date': streak.last_completion_date if streak else None,
                'processed_today': cycle.streak_processed,
            },
            'skills': [
                {
                    'skill': skill.skill,
                    'successful_completions': skill.successful_completions,
                }
                for skill in skills
            ],
        })


class TrainingHistoryView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        raw_limit = request.query_params.get('limit', '20')
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            return Response(
                {'error': 'invalid_limit', 'message': 'limit debe ser un entero entre 1 y 100.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not 1 <= limit <= 100:
            return Response(
                {'error': 'invalid_limit', 'message': 'limit debe ser un entero entre 1 y 100.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        attempts = TrainingAttempt.objects.filter(user=request.user).select_related(
            'exercise', 'cycle'
        ).order_by('-submitted_at', '-pk')[:limit]
        return Response({
            'results': [
                {
                    'exercise_number': attempt.exercise.number,
                    'exercise_name': attempt.exercise.logical_name,
                    'skill': attempt.exercise.skill,
                    'cycle_date': attempt.cycle.cycle_date,
                    'submitted_at': attempt.submitted_at,
                    'attempt_number': attempt.attempt_number,
                    'is_correct': attempt.is_correct,
                    'error_explanation': attempt.error_explanation,
                }
                for attempt in attempts
            ],
            'limit': limit,
        })
