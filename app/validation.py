"""입력 검증: API 계약(docs/api.md)에 맞지 않는 요청을 거부한다."""

SEASONS = {"Winter", "Spring", "Summer", "Autumn"}

# 필드명: (자료형, 최솟값, 최댓값)
NUMERIC_FIELDS = {
    "hour": (int, 0, 23),
    "temperature_c": (float, -30.0, 45.0),
    "humidity_pct": (float, 0.0, 100.0),
    "wind_mps": (float, 0.0, 30.0),
    "rainfall_mm": (float, 0.0, 100.0),
    "snowfall_cm": (float, 0.0, 100.0),
}
REQUIRED = list(NUMERIC_FIELDS) + ["season", "holiday"]


class ValidationError(Exception):
    """사용자에게 그대로 보여줄 수 있는 검증 오류."""


def validate_input(data):
    """검증을 통과하면 정리된 dict를 돌려주고, 아니면 ValidationError를 던진다."""
    if not isinstance(data, dict):
        raise ValidationError("input은 JSON 객체여야 합니다")

    missing = [f for f in REQUIRED if f not in data]
    if missing:
        raise ValidationError(f"필수 필드가 없습니다: {', '.join(missing)}")

    clean = {}
    for name, (typ, lo, hi) in NUMERIC_FIELDS.items():
        value = data[name]
        # bool은 int의 하위 타입이므로 따로 막는다
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(f"{name}은(는) 숫자여야 합니다")
        if typ is int and value != int(value):
            raise ValidationError(f"{name}은(는) 정수여야 합니다")
        if not lo <= value <= hi:
            raise ValidationError(f"{name}은(는) {lo}~{hi} 사이여야 합니다")
        clean[name] = typ(value)

    if data["season"] not in SEASONS:
        raise ValidationError(f"season은 {sorted(SEASONS)} 중 하나여야 합니다")
    clean["season"] = data["season"]

    if not isinstance(data["holiday"], bool):
        raise ValidationError("holiday는 true 또는 false여야 합니다")
    clean["holiday"] = data["holiday"]

    return clean
