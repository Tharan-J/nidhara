# NIDHARA Key User Flows

## Flow 1: First-Run Accessible Onboarding
1. **Splash (`/splash`)**: Warm cream brand reveal, hydrates language/session/consent preferences.
2. **Language Selection (`/language`)**: User picks among 7 Indian scripts (`English`, `தமிழ்`, `हिन्दी`, `తెలుగు`, `ಕನ್ನಡ`, `മലയാളം`, `मराठी`), previews spoken greeting, or launches the instant **Sri Lakshmi Tailoring (தமிழ்)** demo.
3. **Accessible Onboarding (`/onboarding`)**: 3 concise cards with speaker playback explaining record organization, voice-first comfort, explicit permission, and that NIDHARA does not issue/approve loans.
4. **Demo Authentication (`/auth`)**: 10-digit mobile + clearly labeled demo OTP (`123456`).
5. **Granular Consent (`/consent`)**: 5 independent toggles (none pre-selected), each stating what is collected, why, and who receives it.

## Flow 2: Voice-First Demonstration (Sri Lakshmi Tailoring — Tamil)
1. On **Home (`/home`)**, tap **Speak Now** (`இப்போது பேசுங்கள்`).
2. Say or tap `"இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு"` -> Voice Action Router creates a typed `createSaleDraft` proposal -> Confirmation bottom sheet displays ₹5,000, Cash Sale, Self-Declared status -> Entrepreneur confirms -> Entry saved with idempotency key.
3. Say `"துணி வாங்க 2000 ரூபாய் செலவு ஆச்சு"` -> Expense draft prepared & confirmed.
4. Say `"என்னோட வருமானம் எவ்வளவு?"` -> Assistant separates ₹80,000 owner-declared sales from ₹25,000 evidence-supported income and links to **Checking Your Records (`/evidence`)**.
5. Say `"என்ன திட்டம் எனக்கு கிடைக்கும்?"` -> Links to **Government Schemes (`/schemes`)** showing PMMY MUDRA preliminary match, official source link, and missing machine quotation.

## Flow 3: Document Capture & OCR Correction
1. Open **Documents** tab -> tap **Capture or Upload Document**.
2. Choose Camera, Gallery, PDF, or Demo Sample Quotation.
3. App validates file type (`pdf/jpg/jpeg/png`) and max size (`10 MB`), shows upload progress, and opens **Check Extracted Details** with a notice that reading text does not verify the bill automatically.
4. User edits/confirms details -> Document appears in Document Vault.

## Flow 4: Financial Evidence, Graph & Business Report Approval
1. Open **Checking Your Records (`/evidence`)** -> inspect ₹80,000 declared vs ₹25,000 floor vs ₹18,000 review vs ₹22,000 unsupported vs ₹15,000 excluded (circular self-transfer + duplicate) + separate ₹32,000–₹45,000 cost-side range.
2. Tap **Payment Links (`/evidence/graph`)** -> see Order #98 merging 2 UPI instalments (₹6,000 + ₹8,500) into 1 sale (₹14,500).
3. Tap **Replay Proof (`/evidence/income-floor`)** -> inspect deterministic engine version (`nidhara-floor-engine v2.4.0-det`), accepted/excluded reasons, and assumptions.
4. Open **Your Business Report (`/report`)** -> preview summary -> **Review Before Sharing (`/report/approval`)** -> confirm accuracy and preparation consent explicitly.
