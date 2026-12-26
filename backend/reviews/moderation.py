"""Что нельзя публиковать без проверки: контакты, ссылки и мат."""
import re

CONTACTS = re.compile(
    # Телефон. Просто длинный ряд цифр не подходит: «S90 2016-2025» — это машина и годы.
    r"(?<!\d)(?:\+?[78][\s().-]*)?9\d{2}[\s().-]*\d{3}[\s().-]*\d{2}[\s().-]*\d{2}(?!\d)|\+\d[\d\s().-]{9,}"
    r"|https?://|www\."
    r"|\b[\w-]+\.(?:ru|рф|com|net|org|info|online|shop|site|me)\b"
    r"|[\w.+-]+@[\w-]+|(?<!\w)@\w{4,}",
    re.IGNORECASE,
)
PROFANITY = re.compile(
    r"пизд|\bбля[дт]|\bбля\b"
    r"|\b(?:на|по|о|а|до|ни)?ху[йяеёю]"
    r"|\b(?:за|на|по|у|вы|от|отъ|разъ|про|до|пере|при|подъ|съ|объ)?[её]б[аулниёе]"
    r"|\bмуда[кч]|\bг[ао]ндон|\bсук[аи]\b",
    re.IGNORECASE,
)


def needs_check(*texts):
    text = " ".join(texts)
    return bool(CONTACTS.search(text) or PROFANITY.search(text))
