# Onboarding a practice's client: what the market does and what this product does

Researched 11 December 2026 by web search, after the first version of client onboarding was built. Six products. Each claim is the vendor's own page or a vendor-sponsored article unless it says otherwise; none was tried hands-on. Not legal advice.

## The finding

In UK practice software, "client onboarding" does not mean a welcome screen. It means the steps a practice has to finish before it may start work, in one flow:

1. proposal and fee,
2. engagement letter signed,
3. identity and money-laundering checks, with a risk assessment,
4. information gathered on a form,
5. agent authorisation with HMRC (64-8),
6. professional clearance from the previous accountant.

ICAEW's summary of the Money Laundering Regulations 2017 says client due diligence comes before a business relationship is established (icaew.com/regulation/anti-money-laundering/uk-law-and-guidance/money-laundering-regulations-2017). So a practice cannot bring a client on with this product alone today: it covers the invitation and the first visit, and none of steps 1 to 6.

## Products

| Product | What its onboarding covers | Source |
|---|---|---|
| TaxDome | Portal invitation; intake forms ("organisers") saved as templates; engagement letters and proposals signed in the portal; onboarding progress tracked; phone app | taxdome.com/client-portal, taxdome.com/en-gb/tax-organizers, taxdome.com/en-ca/intake-delivery-with-juno, help.taxdome.com/article/34-client-portal |
| Karbon | Invitation email with a one-use "magic link" to a guided account set-up; requests completed without an account or password; link tied to the device and valid 30 days; two-step sign-in optional for the portal but not asked on a magic link; firm logo and colours | karbonhq.com/client-portal, intercom.help/karbon/en/articles/1524694, karbonhq.com/en-GB/release-notes/aug-17-2022 |
| AccountancyManager / BrightManager | Proposal and letter of engagement from one template, signed in the portal, re-signed after 12 months; identity checks and risk assessment; 64-8 sent to HMRC; professional clearance; custom forms chased automatically; Companies House search; over 40 ready-made emails | brightsg.com/en-ie/accountancy-manager/accountancymanager-features, accountingweb.co.uk/node/197374, /node/197049, /node/195994 (sponsored) |
| FigsFlow | Company check, money-laundering check and risk, proposal, engagement letter on one record; the signed letter starts the identity check; proposals and letters from £8 a month, checks £10 a month plus £2.10 each | figsflow.com/uk/platform/onboarding, figsflow.com/uk/?p=29703 |
| IRIS Elements AML | Identity check the client does on any device; risk scoring; from £4.00 a check | iris.co.uk/products/iris-elements/aml |
| Nomi | Identity and money-laundering checks; 64-8 requests; professional clearance letters | nomi.co.uk/all-features/onboarding-made-easy-for-accountants |

## Matrix

F = has it, P = partly, A = absent, ? = not found. "Here" is this product after the form, the letter and the onboarding record were built on 11 December 2026.

| Feature | TaxDome | Karbon | AM / Bright | FigsFlow | IRIS AML | Nomi | Class | Here |
|---|---|---|---|---|---|---|---|---|
| Invitation by emailed link to the practice's own portal | F | F | F | ? | ? | ? | Table stakes | F |
| First access with no password | ? | F | ? | ? | ? | ? | Differentiator | P (one request by link; an account still needs a password) |
| Guided first visit | ? | F | ? | ? | ? | ? | Differentiator | F |
| Information form the client fills in | F | ? | F | ? | ? | ? | Table stakes | F (one fixed form; the practice cannot yet edit it) |
| Engagement letter signed online | F | ? | F | F | ? | ? | Table stakes | P (accepted by typed name against the exact text; no drawn signature, no yearly re-sign) |
| Proposal with fee | F | ? | F | F | ? | ? | Table stakes | A |
| Identity and money-laundering check | ? | ? | F | F | F | F | Table stakes (UK) | A (the practice records a check it did elsewhere) |
| Risk assessment recorded | ? | ? | F | F | F | ? | Table stakes (UK) | P (a risk level and a note, not a scored assessment) |
| 64-8 agent authorisation | ? | ? | F | ? | ? | F | Differentiator (UK) | P (status recorded; nothing is sent to HMRC) |
| Professional clearance letter | ? | ? | F | ? | ? | F | Differentiator (UK) | P (status recorded; no letter is written) |
| Companies House lookup | ? | ? | F | F | ? | ? | Differentiator (UK) | A |
| Practice sees each client's onboarding progress | F | ? | F | F | ? | ? | Table stakes | F (five steps per client, and a count on the client list) |
| Payment set up while onboarding | F | ? | F | ? | ? | ? | Differentiator | A |

## What can be built inside this project's rules

Open source only, no outside service, no vendor dependency.

- **Can be built and tested here:** an information form; an engagement letter the practice writes and the client accepts by typing their name, with the text, name and time recorded; a practice-side onboarding record per client (letter accepted, details complete, identity check done by whom, when, by what method and at what risk level, 64-8 and clearance requested and received), shown across all clients.
- **Cannot, without breaking a rule:** an electronic identity check (every product above buys it from a paid provider) and sending a 64-8 to HMRC (needs the practice's HMRC agent credentials and an outside connection that cannot be tested here). The product can record that these were done elsewhere. It cannot do them.
- **Not checked:** whether a typed-name acceptance satisfies a given professional body or insurer. A solicitor or the practice's own body should say.

## Not found

Prices for TaxDome, Karbon and AccountancyManager onboarding; what any of these show a client on their very first screen, beyond Karbon's "guided account set up"; independent (non-vendor) reviews of any onboarding flow.
