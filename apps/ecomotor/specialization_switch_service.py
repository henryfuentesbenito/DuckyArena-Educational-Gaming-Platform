"""Cambio local con versión y replay persistente para solicitudes identificadas."""

from dataclasses import dataclass
from enum import Enum

from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction

from apps.users.models import UserProfileEcomotor

from . import specialization_service as selection
from .models import CharacterStats, Specialization, UserSpecializationProgress, SpecializationSwitchEvent
from .specialization_service import (
    InconsistentSpecializationStateError, IneligibleSpecializationStageError,
    InvalidSpecializationCodeError, InvalidSpecializationConfigurationError,
    InvalidSpecializationProfileError, SpecializationDatabaseError,
)


class StaleSpecializationStateError(ValueError):
    """El código activo persistido ya no coincide con la precondición recibida."""


class SpecializationSwitchKind(str, Enum):
    FIRST_ACTIVATION = "FIRST_ACTIVATION"
    REACTIVATION = "REACTIVATION"
    UNCHANGED = "UNCHANGED"


@dataclass(frozen=True)
class SpecializationSwitchResult:
    profile_id: int
    specialization_id: int
    specialization_code: str
    progress_id: int
    kind: SpecializationSwitchKind
    version: int = 0
    replayed: bool = False


def switch_active_specialization(profile, target_code, expected_active_code, *, expected_version=None, operation_key=None):
    """Activa una rama o recupera la activa solo si coincide el estado esperado.

    Con versión y clave, protege ABA y devuelve el resultado histórico.
    La firma anterior se conserva para consumidores internos legacy.
    """
    using = selection._profile_alias(profile)
    if not selection._code(target_code) or not selection._code(expected_active_code):
        raise InvalidSpecializationCodeError("Código objetivo o esperado inválido.")
    keyed = expected_version is not None or operation_key is not None
    if keyed and (type(expected_version) is not int or expected_version < 0 or not isinstance(operation_key, str) or not operation_key.strip() or len(operation_key) > 255):
        raise ValueError("Versión y clave de operación requeridas.")
    try:
        with transaction.atomic(using=using):
            current = UserProfileEcomotor.objects.using(using).select_for_update().filter(pk=profile.pk).first()
            if current is None:
                raise InvalidSpecializationProfileError("El perfil ya no existe.")
            if keyed:
                event = SpecializationSwitchEvent.objects.using(using).filter(profile=current, operation_key=operation_key).first()
                if event is not None:
                    if (event.expected_code, event.target_code, event.expected_version) != (expected_active_code, target_code, expected_version):
                        raise ValueError("Clave de cambio reutilizada con otra solicitud.")
                    data = event.result
                    return SpecializationSwitchResult(current.pk, data["specialization_id"], data["specialization_code"], data["progress_id"], SpecializationSwitchKind(data["kind"]), data["version"], True)
                if current.specialization_version != expected_version:
                    raise StaleSpecializationStateError("Versión de especialización obsoleta.")
            stats = CharacterStats.objects.using(using).filter(profile_id=current.pk).first()
            rows = list(UserSpecializationProgress.objects.using(using).filter(profile_id=current.pk))
            try:
                selection._structure(current, stats, using)
                existing = selection._existing_selection(current, rows, using)
                if existing is None:
                    raise ValidationError("El cambio requiere una selección previa.")
            except ValidationError as error:
                raise InconsistentSpecializationStateError("Estado de especialización incompatible.") from error

            if current.active_specialization_code != expected_active_code:
                raise StaleSpecializationStateError("La solicitud tiene un estado esperado obsoleto.")
            if current.active_specialization_code == target_code:
                target, progress = existing
                kind = SpecializationSwitchKind.UNCHANGED
            else:
                selection._eligible(current, using)
                target = Specialization.objects.using(using).filter(code=target_code).first()
                if target is None:
                    raise InvalidSpecializationCodeError("Especialización solicitada inexistente.")
                try:
                    selection._specialization(target, using)
                except ValidationError as error:
                    raise InconsistentSpecializationStateError("Especialización persistida inválida.") from error
                progress = next((row for row in rows if row.specialization_id == target.pk), None)
                if progress is None:
                    progress = UserSpecializationProgress.objects.using(using).create(
                        profile_id=current.pk, specialization_id=target.pk, domain_xp_total=0,
                    )
                    kind = SpecializationSwitchKind.FIRST_ACTIVATION
                else:
                    kind = SpecializationSwitchKind.REACTIVATION
                current.active_specialization_code = target.code
                current.specialization_version += 1
                current.save(using=using, update_fields=["active_specialization_code", "specialization_version"])
            result = SpecializationSwitchResult(current.pk, target.pk, target.code, progress.pk, kind, current.specialization_version)
            if keyed:
                SpecializationSwitchEvent.objects.using(using).create(profile=current, operation_key=operation_key, expected_code=expected_active_code, target_code=target_code, expected_version=expected_version, result={"specialization_id": target.pk, "specialization_code": target.code, "progress_id": progress.pk, "kind": kind.value, "version": current.specialization_version})
            return result
    except DatabaseError as error:
        raise SpecializationDatabaseError("Cambio abortado por fallo de BD.") from error
