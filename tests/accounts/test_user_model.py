import pytest
from django.db import IntegrityError, transaction

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_email_is_saved_lowercase():
    user = User.objects.create_user(" Staff@Example.COM ", "test-password", name="담당자")
    assert user.email == "staff@example.com"
    assert user.check_password("test-password")
    assert User.objects.get_by_natural_key("STAFF@example.com") == user


def test_email_is_unique_regardless_of_case():
    User.objects.create_user("staff@example.com", "test-password")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("STAFF@example.com", "test-password")


def test_uppercase_email_written_past_save_is_rejected_by_database():
    user = User.objects.create_user("staff@example.com", "test-password")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(email="A@B.C")


def test_user_has_no_staff_or_superuser_flags():
    user = User.objects.create_user("staff@example.com", "test-password")
    assert not hasattr(user, "is_staff")
    assert not hasattr(user, "is_superuser")
