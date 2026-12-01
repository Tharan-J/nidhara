# NIDHARA Design System Specification

> **Philosophy:** Warm Indian Organic Modernism + Voice-First Tactile Utility
>
> Designed for trust, dignity, outdoor legibility, and low-digital-literacy accessibility across India's MSME ecosystem.

## 1. Reference Audit Note

During Phase 0 repository inspection, `design_reference/` and `docs/Tech4Bharat - Team Secants.pdf` were not present in the workspace directory (`Nidhara` was freshly initialized). All design tokens, typography scales, layout hierarchies, component patterns, and screen requirements are faithfully implemented from the finalized specification in the Master Product Engineering Specification.

## 2. Color Tokens (`lib/app/theme/app_colors.dart`)

| Token | Hex | Semantic Role |
|---|---|---|
| `forestGreen` | `#0B5D3B` | Primary brand color, primary CTAs, active tabs, trust badges |
| `leafGreen` | `#2E9E3E` | Positive progression, verified states, secondary accents |
| `sunriseOrange` | `#F59A1B` | Voice-first Speak Now CTA highlight, active attention indicators |
| `warmCream` | `#FAF8F3` | Primary scaffold background — warm, paper-like, low glare |
| `brandNavy` | `#0F2A5C` | High-trust headings, official scheme badges, financial figures |
| `mintSurface` | `#E3F2EA` | Featured cards, voice-first hero surface, mint gradient stops |
| `subtleMintSurface` | `#F1F8F4` | Nested info panels, subtle section containers |
| `whiteCard` | `#FFFFFF` | Primary elevated card surface |
| `cardBorder` | `#E9E5DD` | Warm neutral 1dp hairline border |
| `primaryText` | `#132219` | High-contrast body and title copy (>12:1 on Warm Cream) |
| `secondaryText` | `#58695F` | Captions, metadata, helper descriptions (>5.5:1 on Warm Cream) |
| `destructiveRed` | `#E03A3A` | Errors, unsupported/rejected claims, destructive actions |
| `assistantChatBubble` | `#EBF3FB` | Left-aligned NIDHARA assistant speech bubbles |
| `userChatBubble` | `#FDE6D2` | Right-aligned entrepreneur speech bubbles |
| `completedBackground` | `#DCF5E6` | Completed badge/pill background |
| `inProgressBackground` | `#FFF1C9` | In-progress / review badge background |
| `inProgressText` | `#8C5200` | High-contrast amber text inside in-progress chips |

## 3. Typography (`lib/app/theme/app_typography.dart`)

- **Latin / English:** Plus Jakarta Sans (with local system sans fallback when bundled assets are absent)
- **Indic Scripts:** Platform Noto Sans Indic / Mukta Malar fallback stack (`Noto Sans Tamil`, `Noto Sans Devanagari`, `Noto Sans Telugu`, `Noto Sans Kannada`, `Noto Sans Malayalam`, `Roboto`) with no runtime remote font downloads.
- **Line Height Policy:** Minimum `1.35`–`1.48` line height on body and regional script labels so Tamil vowel signs (உயிர்மெய் குறியீடுகள்) and Devanagari matras are never clipped.
- **Scale:**
  - Hero Heading: `28–34sp` Bold
  - Page Heading: `24sp` Bold
  - Section Heading: `18–20sp` SemiBold
  - Body Text: `15–16sp` Regular/Medium
  - Secondary Text: `13–14sp` Regular
  - Button Labels: `15–16sp` SemiBold

## 4. Spacing, Radii, and Touch Targets

- **Screen Horizontal Padding:** `16dp`–`20dp`
- **Card Padding:** `16dp`–`20dp`
- **Section Spacing:** `12dp`–`16dp`
- **Card Corner Radius:** `20dp`–`24dp` (`22dp` default)
- **Primary Button Height:** `52dp`, pill-shaped (`999dp` radius)
- **Minimum Touch Target:** `48 × 48dp` across all interactive icons, chips, and buttons
- **Bottom Navigation Bar:** `64dp` + bottom safe-area inset, 4 destinations (`Home`, `Schemes`, `Documents`, `More`)

## 5. Motion System (`lib/app/theme/app_motion.dart`)

| Interaction | Duration | Curve |
|---|---|---|
| Button feedback | `120ms` | `Curves.easeOut` |
| Small UI transitions | `180ms` | `Curves.easeInOutCubic` |
| Screen transitions | `280ms` | `Curves.easeOutCubic` |
| Bottom sheets | `340ms` | `Curves.easeOutCubic` |
| Success checkmark | `480ms` | `Curves.easeOutBack` |
| Financial progress transitions | `650ms` | `Curves.easeOutCubic` |
| Brand reveal | `950ms` | `Curves.easeOutCubic` |

All animations honor `MediaQuery.disableAnimationsOf(context)` for reduced-motion accessibility.
