from typing import TypedDict


class User(TypedDict):
    id: int
    name: str


USERS: dict[int, User] = {
    1: {"id": 1, "name": "Alice"},
    2: {"id": 2, "name": "Bob"},
}


def get_user_by_id(user_id: int) -> User | None:
    """根据用户 ID 查询用户。"""
    return USERS.get(user_id)


def get_user_name(user_id: int) -> str:
    """根据用户 ID 获取用户名。"""
    user = get_user_by_id(user_id)

    if user is None:
        raise ValueError(f"User {user_id} not found")

    return user["name"]
