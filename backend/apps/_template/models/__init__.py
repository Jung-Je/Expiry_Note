"""모델 패키지. `makemigrations`가 찾을 수 있게 모든 모델을 여기서 import한다."""

from apps._template.models.example import ExampleModel

__all__ = [
    "ExampleModel",
]
