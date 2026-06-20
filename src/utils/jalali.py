import jdatetime


def today_jalali() -> str:
    today = jdatetime.date.today()
    return f"{today.year:04d}/{today.month:02d}/{today.day:02d}"


def now_jalali_month() -> int:
    return jdatetime.datetime.now().month
