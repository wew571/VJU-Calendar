# -*- coding: utf-8 -*-
"""Dat webapp/ vao sys.path de cac test import duoc module backend
(`from app import app`, `import api.manual_section`, ...) khi chay
`py -m pytest test/` tu thu muc goc du an."""

import sys
from pathlib import Path

import pytest

WEBAPP_DIR = Path(__file__).resolve().parent.parent / "webapp"
TEST_DIR = Path(__file__).resolve().parent
if str(WEBAPP_DIR) not in sys.path:
    sys.path.insert(0, str(WEBAPP_DIR))
if str(TEST_DIR) not in sys.path:
    sys.path.insert(0, str(TEST_DIR))
from client_helpers import authenticated_test_client


@pytest.fixture
def assistant_client(tmp_path):
    from app import app

    return authenticated_test_client(app, tmp_path / "users.sqlite3")
