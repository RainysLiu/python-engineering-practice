import pytest

from app.user_service import get_user_by_id, get_user_name


def test_get_user_by_id():
    user = get_user_by_id(1)

    assert user is not None
    assert user["id"] == 1
    assert user["name"] == "Alice"


def test_get_user_by_id_not_found():
    user = get_user_by_id(999)

    assert user is None


def test_get_user_name():
    name = get_user_name(1)

    assert name == "Alice"


def test_get_user_name_not_found():
    with pytest.raises(ValueError, match="User 999 not found"):
        get_user_name(999)
