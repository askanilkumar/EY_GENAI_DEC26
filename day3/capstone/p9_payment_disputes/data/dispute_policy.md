# Meridian Retail Bank — Payments Disputes Policy (summary, made up for training)

## failed_debit
UPI or card payment failed but the account was debited. The amount must be reversed automatically within T+1 working day (TAT). If not reversed within the TAT, Meridian pays the customer compensation of 100 rupees per day of delay, without the customer asking.

## atm_not_dispensed
ATM did not dispense cash but the account was debited. Reverse within T+5 days (TAT). After the TAT, compensation is 100 rupees per day of delay.

## duplicate_debit
The same merchant and amount debited twice within 10 minutes. Confirm with the merchant acquirer and refund the duplicate within 7 working days. Do not refund before the duplicate is confirmed in the transaction log.

## chargeback
Goods or services not received, or not as described. The customer can raise a chargeback within 120 days of the transaction. Collect the order proof and the customer's attempt to contact the merchant. Provisional credit is given only after the card network accepts the chargeback.

## refund_request
Merchant promised a refund that has not arrived. Ask the merchant acquirer for the refund ARN. If there is no ARN after 15 days, convert it to a chargeback.

## settlement_mismatch
Wire or NEFT sent but the beneficiary says not received. Trace the payment with the correspondent bank using the reference. Cases above 1 lakh rupees go to Payments Operations (high value).

## fraud
The customer says they did not make the transaction. Block the card at once and hand over to the Fraud team. Customer liability is zero if reported within 3 working days.

## Customer communication
Always quote the case ID. Give the next step and the date by which it will happen. Never promise a refund before the rules above allow it. Never ask for an OTP, PIN or password.
