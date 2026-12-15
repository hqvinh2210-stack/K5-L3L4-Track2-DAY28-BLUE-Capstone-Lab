"""Cau hinh chung cho pytest.

JWT_SECRET phai co TRUOC khi import shared.auth.jwt: module do fail fast khi thieu bien.
"""

import os

os.environ.setdefault("JWT_SECRET", "test-secret-khong-dung-cho-production")
