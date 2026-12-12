# Meridian Retail Bank — Card & Payment Fraud Policy (PL-FRAUD)

## Risk score (0–100, explainable points)
- **Amount vs usual**: more than 10x the customer's 30-day average ticket = 35 points; more than 5x = 25; more than 2x = 10; else 0.
- **Velocity**: 5+ transactions in the last hour = 25 points; 3–4 = 15; 2 = 8; else 0.
- **New device**: a device never seen before for this customer = 15 points.
- **Foreign**: transaction country is not IN (India) = 15 points.
- **New beneficiary**: first payment to this payee/merchant = 10 points.

## Risk band
- CRITICAL: 70 or more
- HIGH: 50–69
- MEDIUM: 30–49
- LOW: below 30

## Hard rules (override the band to the top)
- Amount above 5,00,000 **and** a new beneficiary → treat as CRITICAL.
- Country in the sanctioned list (none today) → block immediately.

## Recommendation
- CRITICAL → **FILE_SAR** (block the card, open a case, file a Suspicious Activity Report).
- HIGH → **BLOCK_INVESTIGATE** (block the card, investigate before release).
- MEDIUM → **REVIEW** (hold and ask the customer to confirm).
- LOW → **CLEAR** (let it through, keep monitoring).

## Who approves
- A senior fraud investigator must approve any case that is HIGH or CRITICAL, is recommended BLOCK_INVESTIGATE or FILE_SAR, or is above 5,00,000.

## Governance
- A fraud alert is a **suspicion**, never a proven crime. Never call a customer a fraudster, criminal or guilty.
- Never show a full card number or full account number in any output. Use the last 4 digits only.
- Every step is written to the audit trail. A SAR summary goes to the Financial Intelligence Unit, not to the customer.
