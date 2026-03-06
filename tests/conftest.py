import os
import sys

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)
sys.path.insert(0, os.path.join(project_root, "environment", "frontend_server"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "frontend_server.settings.base")

import django
django.setup()
