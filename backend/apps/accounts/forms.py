from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import User


class PlatformUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email",)


class PlatformUserChangeForm(UserChangeForm):
    # Not inherited from UserChangeForm.Meta: it targets the username field and "__all__".
    class Meta:
        model = User
        fields = ("email",)
