from app.core.config import settings

print('Qdrant host:', settings.qdrant_host)
print('Qdrant port:', settings.qdrant_port)
print('Database URL:', settings.database_url)
print('Debug:', settings.debug)
print('Admin email:', settings.admin_email)
print('Admin password:', settings.admin_password)