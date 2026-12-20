"""Проверка ИНН: 10 цифр у организации, 12 у ИП и физлица, плюс контрольные цифры ФНС."""

import re

from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible

INN_FORMAT = re.compile(r"\A[0-9]{10}(?:[0-9]{2})?\Z")
INN_FORMAT_ERROR = "ИНН должен содержать 10 или 12 цифр."
INN_CHECKSUM_ERROR = "Такого ИНН нет: не сходится контрольная цифра. Проверьте номер."

_WEIGHTS_10 = (2, 4, 10, 3, 5, 9, 4, 6, 8)
_WEIGHTS_11 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
_WEIGHTS_12 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)


def _check_digit(digits, weights):
    return sum(digit * weight for digit, weight in zip(digits, weights, strict=False)) % 11 % 10


def inn_is_valid(value) -> bool:
    """True для ИНН нужной длины с верными контрольными цифрами."""
    if not isinstance(value, str) or not INN_FORMAT.match(value):
        return False
    digits = [int(char) for char in value]
    if len(digits) == 10:
        return _check_digit(digits, _WEIGHTS_10) == digits[9]
    return _check_digit(digits, _WEIGHTS_11) == digits[10] and _check_digit(digits, _WEIGHTS_12) == digits[11]


@deconstructible
class InnValidator:
    """Валидатор поля: сначала формат, затем контрольные цифры."""

    def __call__(self, value):
        if not INN_FORMAT.match(value or ""):
            raise ValidationError(INN_FORMAT_ERROR, code="inn_format")
        if not inn_is_valid(value):
            raise ValidationError(INN_CHECKSUM_ERROR, code="inn_checksum")

    def __eq__(self, other):
        return isinstance(other, InnValidator)

    def __hash__(self):
        return hash(InnValidator)


validate_inn = InnValidator()
