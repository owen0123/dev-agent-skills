#!/usr/bin/env python3
"""Zero-dependency CLI & library for Thailand developer specifications.

Covers:
1. PromptPay EMVCo QR payload generation and CRC-16/CCITT-FALSE verification.
2. Thai 13-digit National ID checksum validation & synthetic ID helper.
3. Safe Buddhist Era (พ.ศ. / B.E.) <-> C.E. date conversion.
4. LINE Messaging API Flex Message JSON structural validation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

PROMPTPAY_AID = "A000000677010111"
VALID_BOX_LAYOUTS = {"horizontal", "vertical", "baseline"}
VALID_ACTION_SCHEMES = ("https://", "http://", "line://", "tel:", "mailto:")


def crc16_ccitt_false(data: bytes) -> int:
    """Compute CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF)."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def _parse_tlv(payload: str) -> dict[str, str]:
    idx = 0
    tags: dict[str, str] = {}
    while idx < len(payload):
        if idx + 4 > len(payload):
            raise ValueError(f"Truncated TLV header at offset {idx}")
        tag = payload[idx : idx + 2]
        length_str = payload[idx + 2 : idx + 4]
        if not length_str.isdigit():
            raise ValueError(f"Non-numeric TLV length '{length_str}' for tag {tag}")
        length = int(length_str)
        val_start = idx + 4
        val_end = val_start + length
        if val_end > len(payload):
            raise ValueError(f"Truncated TLV value for tag {tag}")
        tags[tag] = payload[val_start:val_end]
        idx = val_end
    return tags


def generate_promptpay_payload(target: str, amount: float | None = None) -> str:
    """Build a valid EMVCo PromptPay QR string with CRC-16 tag 63."""
    digits = re.sub(r"[-\s]", "", target.strip())
    if not digits.isdigit():
        raise ValueError("PromptPay target must contain digits (and optional '-' or spaces).")

    if len(digits) == 10 and digits.startswith("0"):
        sub_tag = "01"
        formatted_target = "0066" + digits[1:]
    elif len(digits) == 13:
        sub_tag = "02"
        formatted_target = digits
    elif len(digits) == 15:
        sub_tag = "03"
        formatted_target = digits
    else:
        raise ValueError(
            "Unsupported target length. Expected 10-digit mobile (0...), "
            "13-digit National/Tax ID, or 15-digit e-Wallet ID."
        )

    if amount is not None:
        if amount <= 0:
            raise ValueError("Amount must be positive when specified.")
        init_method = "12"
    else:
        init_method = "11"

    merchant_info = _tlv("00", PROMPTPAY_AID) + _tlv(sub_tag, formatted_target)
    parts = [
        _tlv("00", "01"),
        _tlv("01", init_method),
        _tlv("29", merchant_info),
        _tlv("53", "764"),
    ]
    if amount is not None:
        parts.append(_tlv("54", f"{amount:.2f}"))
    parts.append(_tlv("58", "TH"))

    body = "".join(parts) + "6304"
    crc = crc16_ccitt_false(body.encode("ascii"))
    return f"{body}{crc:04X}"


def verify_promptpay_payload(payload: str) -> dict[str, Any]:
    """Validate PromptPay EMVCo structure and CRC-16/CCITT-FALSE checksum."""
    errors: list[str] = []
    parsed: dict[str, Any] = {}

    if len(payload) < 8 or not payload[-8:-4] == "6304":
        errors.append("Payload must end with CRC tag '6304' followed by 4 hex digits.")
        return {"valid": False, "errors": errors, "parsed": parsed}

    body_for_crc = payload[:-4]
    expected_crc = f"{crc16_ccitt_false(body_for_crc.encode('ascii')):04X}"
    actual_crc = payload[-4:].upper()
    if expected_crc != actual_crc:
        errors.append(f"CRC mismatch: expected {expected_crc}, got {actual_crc}.")

    try:
        tags = _parse_tlv(payload)
    except ValueError as exc:
        errors.append(str(exc))
        return {"valid": False, "errors": errors, "parsed": parsed}

    if tags.get("00") != "01":
        errors.append(f"Tag 00 must be '01', got '{tags.get('00')}'.")
    if tags.get("53") != "764":
        errors.append(f"Tag 53 (currency) must be '764' (THB), got '{tags.get('53')}'.")
    if tags.get("58") != "TH":
        errors.append(f"Tag 58 (country) must be 'TH', got '{tags.get('58')}'.")

    if "29" not in tags:
        errors.append("Missing tag 29 (PromptPay merchant account).")
    else:
        sub = _parse_tlv(tags["29"])
        if sub.get("00") != PROMPTPAY_AID:
            errors.append(f"Invalid PromptPay AID: '{sub.get('00')}'.")
        if "01" in sub:
            parsed["target_type"] = "mobile"
            raw_mob = sub["01"]
            parsed["target"] = (
                "0" + raw_mob[4:] if raw_mob.startswith("0066") else raw_mob
            )
        elif "02" in sub:
            parsed["target_type"] = "national_or_tax_id"
            parsed["target"] = sub["02"]
        elif "03" in sub:
            parsed["target_type"] = "ewallet"
            parsed["target"] = sub["03"]
        else:
            errors.append("Tag 29 missing target sub-tag (01, 02, or 03).")

    if "54" in tags:
        parsed["amount"] = tags["54"]
    parsed["initiation_method"] = (
        "dynamic" if tags.get("01") == "12" else "static"
    )
    parsed["crc"] = actual_crc
    return {"valid": len(errors) == 0, "errors": errors, "parsed": parsed}


def verify_thai_id(id_str: str) -> bool:
    """Validate a 13-digit Thai National ID using the official Mod-11 check."""
    digits = re.sub(r"[-\s]", "", id_str.strip())
    if len(digits) != 13 or not digits.isdigit():
        return False
    total = sum(int(digits[i]) * (13 - i) for i in range(12))
    check = (11 - (total % 11)) % 10
    return check == int(digits[12])


def generate_synthetic_thai_id(prefix12: str) -> str:
    """Compute check digit for a 12-digit synthetic test prefix."""
    digits = re.sub(r"[-\s]", "", prefix12.strip())
    if len(digits) != 12 or not digits.isdigit():
        raise ValueError("prefix12 must contain exactly 12 digits.")
    total = sum(int(digits[i]) * (13 - i) for i in range(12))
    check = (11 - (total % 11)) % 10
    return f"{digits}{check}"


def _parse_date_parts(date_str: str) -> tuple[int, int, int, str]:
    s = date_str.strip()
    m_iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        return int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)), "iso"
    m_dmy = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s)
    if m_dmy:
        return int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)), "dmy"
    raise ValueError(f"Unsupported date format '{date_str}'. Use YYYY-MM-DD or DD/MM/YYYY.")


def _format_date_parts(year: int, month: int, day: int, fmt: str) -> str:
    if fmt == "iso":
        return f"{year:04d}-{month:02d}-{day:02d}"
    return f"{day:02d}/{month:02d}/{year:04d}"


def be_to_ce_date(be_date_str: str) -> str:
    """Convert Buddhist Era (พ.ศ.) date string to Common Era (ค.ศ.)."""
    year_be, month, day, fmt = _parse_date_parts(be_date_str)
    if year_be < 2400:
        raise ValueError(
            f"Year {year_be} looks like C.E. already (expected B.E. >= 2400)."
        )
    year_ce = year_be - 543
    dt.date(year_ce, month, day)  # validates leap year in Gregorian calendar
    return _format_date_parts(year_ce, month, day, fmt)


def ce_to_be_date(ce_date_str: str) -> str:
    """Convert Common Era (ค.ศ.) date string to Buddhist Era (พ.ศ.)."""
    year_ce, month, day, fmt = _parse_date_parts(ce_date_str)
    if year_ce >= 2400:
        raise ValueError(
            f"Year {year_ce} looks like B.E. already (expected C.E. < 2400)."
        )
    dt.date(year_ce, month, day)
    return _format_date_parts(year_ce + 543, month, day, fmt)


def _validate_action(action: Any, path: str, errors: list[str]) -> None:
    if not isinstance(action, dict):
        errors.append(f"{path}.action must be an object.")
        return
    atype = action.get("type")
    if atype == "uri":
        uri = action.get("uri", "")
        if not isinstance(uri, str) or not uri.startswith(VALID_ACTION_SCHEMES):
            errors.append(
                f"{path}.action.uri must start with one of {VALID_ACTION_SCHEMES}."
            )
    elif atype == "postback":
        if not isinstance(action.get("data"), str) or not action["data"]:
            errors.append(f"{path}.action.data must be a non-empty string for postback.")
    elif atype == "message":
        if not isinstance(action.get("text"), str) or not action["text"]:
            errors.append(f"{path}.action.text must be a non-empty string for message.")
    elif atype not in {"datetimepicker", "camera", "cameraRoll", "location", "clipboard"}:
        errors.append(f"{path}.action.type '{atype}' is not a valid LINE action type.")


def _validate_component(comp: Any, path: str, errors: list[str]) -> None:
    if not isinstance(comp, dict):
        errors.append(f"{path} must be an object.")
        return
    if "children" in comp:
        errors.append(f"{path} uses invalid key 'children' (must be 'contents').")
    if "flex" in comp and not isinstance(comp["flex"], int):
        errors.append(f"{path}.flex must be an integer.")

    ctype = comp.get("type")
    if ctype == "box":
        layout = comp.get("layout")
        if layout not in VALID_BOX_LAYOUTS:
            errors.append(
                f"{path}.layout must be one of {sorted(VALID_BOX_LAYOUTS)}, got '{layout}'."
            )
        contents = comp.get("contents")
        if not isinstance(contents, list):
            errors.append(f"{path}.contents must be a list.")
        else:
            for idx, child in enumerate(contents):
                _validate_component(child, f"{path}.contents[{idx}]", errors)
    elif ctype == "text":
        txt = comp.get("text")
        if not isinstance(txt, str) or not txt:
            errors.append(f"{path}.text must be a non-empty string.")
    elif ctype == "button":
        _validate_action(comp.get("action"), path, errors)
    elif ctype == "image":
        url = comp.get("url", "")
        if not isinstance(url, str) or not url.startswith("https://"):
            errors.append(f"{path}.url for image must start with 'https://'.")
    elif ctype in {"separator", "spacer", "filler", "icon", "span"}:
        pass
    else:
        errors.append(f"{path}.type '{ctype}' is invalid or missing.")


def _validate_bubble(bubble: Any, path: str, errors: list[str]) -> None:
    if not isinstance(bubble, dict) or bubble.get("type") != "bubble":
        errors.append(f"{path} must be a bubble object with type='bubble'.")
        return
    sections = ("header", "hero", "body", "footer")
    if not any(sec in bubble for sec in sections):
        errors.append(f"{path} must contain at least one section ({', '.join(sections)}).")
    for sec in ("header", "body", "footer"):
        if sec in bubble:
            _validate_component(bubble[sec], f"{path}.{sec}", errors)


def validate_line_flex(data: dict[str, Any]) -> list[str]:
    """Validate LINE Flex wrapper message or container, returning error strings."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Root payload must be a JSON object."]

    root_type = data.get("type")
    container = data
    path = "$"

    if root_type == "flex":
        alt_text = data.get("altText")
        if not isinstance(alt_text, str) or not alt_text.strip():
            errors.append("$.altText is required and must be a non-empty string.")
        elif len(alt_text) > 400:
            errors.append(f"$.altText exceeds 400 characters ({len(alt_text)}).")
        if "contents" not in data:
            errors.append("$.contents is required inside a 'flex' wrapper.")
            return errors
        container = data["contents"]
        path = "$.contents"

    if not isinstance(container, dict):
        errors.append(f"{path} must be a bubble or carousel object.")
        return errors

    ctype = container.get("type")
    if ctype == "bubble":
        _validate_bubble(container, path, errors)
    elif ctype == "carousel":
        bubbles = container.get("contents")
        if not isinstance(bubbles, list) or not (1 <= len(bubbles) <= 12):
            errors.append(f"{path}.contents must contain 1 to 12 bubbles.")
        else:
            for idx, b in enumerate(bubbles):
                _validate_bubble(b, f"{path}.contents[{idx}]", errors)
    else:
        errors.append(f"{path}.type must be 'bubble' or 'carousel', got '{ctype}'.")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thai Dev Kit CLI utilities.")
    sub = parser.add_subparsers(dest="domain", required=True)

    # promptpay
    pp = sub.add_parser("promptpay", help="Generate or verify PromptPay QR payload.")
    pp_sub = pp.add_subparsers(dest="action", required=True)
    pp_gen = pp_sub.add_parser("generate")
    pp_gen.add_argument("--target", required=True)
    pp_gen.add_argument("--amount", type=float, default=None)
    pp_ver = pp_sub.add_parser("verify")
    pp_ver.add_argument("payload")

    # thai-id
    tid = sub.add_parser("thai-id", help="Verify Thai 13-digit National ID.")
    tid_sub = tid.add_subparsers(dest="action", required=True)
    tid_ver = tid_sub.add_parser("verify")
    tid_ver.add_argument("id_number")

    # be-date
    bd = sub.add_parser("be-date", help="Convert B.E. <-> C.E. dates safely.")
    bd_sub = bd.add_subparsers(dest="action", required=True)
    bd_ce = bd_sub.add_parser("to-ce")
    bd_ce.add_argument("date")
    bd_be = bd_sub.add_parser("to-be")
    bd_be.add_argument("date")

    # line-flex
    lf = sub.add_parser("line-flex", help="Validate LINE Flex Message JSON.")
    lf_sub = lf.add_subparsers(dest="action", required=True)
    lf_val = lf_sub.add_parser("validate")
    lf_val.add_argument("json_file")

    args = parser.parse_args(argv)

    try:
        if args.domain == "promptpay":
            if args.action == "generate":
                print(generate_promptpay_payload(args.target, args.amount))
                return 0
            res = verify_promptpay_payload(args.payload)
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0 if res["valid"] else 1

        if args.domain == "thai-id":
            ok = verify_thai_id(args.id_number)
            print(json.dumps({"id": args.id_number, "valid": ok}))
            return 0 if ok else 1

        if args.domain == "be-date":
            out = (
                be_to_ce_date(args.date)
                if args.action == "to-ce"
                else ce_to_be_date(args.date)
            )
            print(out)
            return 0

        if args.domain == "line-flex":
            data = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
            errs = validate_line_flex(data)
            print(json.dumps({"valid": len(errs) == 0, "errors": errs}, indent=2))
            return 0 if not errs else 1
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
