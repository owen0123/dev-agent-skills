# Thailand Developer Technical Reference

## 1. PromptPay EMVCo QR TLV Layout
Each field is formatted as `TAG (2) + LENGTH (2) + VALUE`:

| Tag | Name | Value / Sub-tags |
|---|---|---|
| `00` | Payload Format Indicator | `01` |
| `01` | Point of Initiation Method | `11` (static / reusable), `12` (dynamic with amount) |
| `29` | Merchant Account (PromptPay) | `00`: `A000000677010111`; `01`: mobile `0066...` (13 chars); `02`: Nat/Tax ID (13 digits); `03`: e-Wallet (15 digits) |
| `53` | Transaction Currency | `764` (ISO 4217 THB) |
| `54` | Transaction Amount | Optional decimal string e.g. `150.00` |
| `58` | Country Code | `TH` |
| `63` | CRC | `6304` + 4-char uppercase hex of CRC-16/CCITT-FALSE |

**CRC-16/CCITT-FALSE parameters:** poly `0x1021`, init `0xFFFF`, `refin=False`, `refout=False`, `xorout=0x0000`.
Test vector: `"123456789"` -> `0x29B1`.

## 2. Thai National ID Checksum (Mod-11)
For digits $d_0 \dots d_{12}$:
$$d_{12} = \left(11 - \left(\sum_{i=0}^{11} d_i \cdot (13 - i)\right) \bmod 11\right) \bmod 10$$

## 3. Buddhist Era (พ.ศ. / B.E.) Date Pitfalls
- **Offset:** $\text{B.E.} = \text{C.E.} + 543$.
- **Leap-year trap:** Validate leap years in C.E. (`year_be - 543`), NOT directly in `year_be`! For example, `2567 - 543 = 2024` is a leap year (`2567-02-29` is valid), even though `2567 % 4 != 0`.
- **Double-conversion guard:** Years `< 2400` are almost never valid modern B.E. timestamps, and years `>= 2400` are almost never C.E.

## 4. LINE Flex Message Core Schema Rules
- Wrapper object: `{"type": "flex", "altText": "<= 400 chars>", "contents": <bubble|carousel>}`.
- `carousel`: `contents` is a list of `1` to `12` `bubble` objects.
- `bubble`: allowed section keys `header`, `hero`, `body`, `footer`, `styles`, `size`, `direction`.
- `box`: requires `layout` in `{"horizontal", "vertical", "baseline"}` and list `contents` (never `children`).
- `action`: `uri` actions require `https://`, `http://`, `line://`, `tel:`, or `mailto:`; `postback` requires non-empty `data`; `message` requires non-empty `text`.
