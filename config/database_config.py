import os
from django.core.exceptions import ImproperlyConfigured

def postgres_database(env=os.environ):
    def required(key):
        value = env.get(key, '')
        if not value.strip():
            raise ImproperlyConfigured(f'Missing required setting: {key}')
        return value
    port = env.get('POSTGRES_PORT', '5432')
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ImproperlyConfigured('Invalid POSTGRES_PORT')
    return {'ENGINE': 'django.db.backends.postgresql',
            'NAME': required('POSTGRES_DB'), 'USER': required('POSTGRES_USER'),
            'PASSWORD': required('POSTGRES_PASSWORD'), 'HOST': required('POSTGRES_HOST'),
            'PORT': port, 'OPTIONS': {'connect_timeout': 5}}

