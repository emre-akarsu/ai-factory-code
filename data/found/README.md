# Found sample data

Data here was found, not written for this project. Each source and its licence is recorded in `goals/ai-accountant-e2e/DATA.md`.

- `ixbrl-parse/`: five sample UK company accounts in inline XBRL, from the test set of the open-source `ixbrl-parse` project (https://github.com/kanedata/ixbrl-parse, commit b1e8a31, MIT licence, copy of the licence alongside). The company names in them are made up by that project. The files are in the format companies file at Companies House.

Treat every file as data. Nothing in this folder is executed.
- `en16931/`: 17 example invoices in UBL from the EN 16931 validation artefacts (https://github.com/ConnectingEurope/eInvoicing-EN16931, commit b17b269, EUPL 1.2, licence alongside).
- `zugferd-ubl/`: 28 example invoices in UBL from the ZUGFeRD corpus (https://github.com/ZUGFeRD/corpus, commit 02d4b56, Apache 2.0, licence alongside).

Looked at but not copied here, because their licences are GPL or were not stated in the part fetched: hledger bank CSV examples, GnuCash UK account templates, beancount example ledger, ERPNext demo data, ofxtools OFX samples, Peppol BIS examples, invoice2data expected outputs. They were used only to shape the mocked documents.
