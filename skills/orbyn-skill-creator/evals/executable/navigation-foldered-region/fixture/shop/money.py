"""Money is kept in integer cents."""


def to_cents(amount):
    """Convert a decimal string such as '12.50' to cents."""
    whole, _, frac = str(amount).partition('.')
    frac = (frac + '00')[:2]
    sign = -1 if whole.startswith('-') else 1
    return sign * (abs(int(whole or '0')) * 100 + int(frac))


def format_money(cents):
    sign = '-' if cents < 0 else ''
    cents = abs(cents)
    return f'{sign}${cents // 100}.{cents % 100:02d}'


def percent_of(cents, percent):
    """Percent of an amount, rounded half up to the nearest cent."""
    return (cents * percent + 50) // 100
