from domain.roles import ROLE_CAPABILITIES, ROLE_LABELS, has_capability, is_role


def test_backend_defines_the_existing_business_roles():
    assert set(ROLE_CAPABILITIES) == {"gdct", "dpct", "assistant", "resident", "viewer"}
    assert set(ROLE_LABELS) == set(ROLE_CAPABILITIES)


def test_role_capabilities_follow_the_current_workflow():
    assert has_capability("gdct", "schedule")
    assert has_capability("gdct", "manage_guests")
    assert not has_capability("dpct", "schedule")
    assert has_capability("dpct", "manage_guests")
    assert has_capability("assistant", "manage_data")
    assert has_capability("resident", "declare_own_availability")
    assert not has_capability("resident", "manage_guests")
    assert not has_capability("viewer", "schedule")


def test_unknown_roles_never_receive_capabilities():
    assert not is_role("administrator")
    assert not has_capability("administrator", "manage_data")
