import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_motion.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_logo_mark.dart';
import '../../consent/domain/consent_state.dart';

/// Screen 01 — Authoritative Splash / Loading Screen matching design/loading/code.html.
///
/// Features:
/// 1. Warm parchment cream canvas background (#FAF7F2)
/// 2. Smooth staggered entrance animation (Logo scale/fade + Text slide/fade + Illustration & Footer reveal)
/// 3. Official Nidhara Brand Logo (144x144dp) + Title & Subtitle (#0F2B5C) in Inter typography
/// 4. Comfortable top spacing lowering the brand header
/// 5. Rural Entrepreneurship Ecosystem vector illustration (tailor lady, dairy cow & milk cans, workshop welder)
/// 6. Core Pillars Motto: "Dream • Plan • Grow" + pulsing capsule loading indicator
class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen>
    with TickerProviderStateMixin {
  late final AnimationController _pulseController;
  late final AnimationController _entranceController;

  late final Animation<double> _logoFade;
  late final Animation<double> _logoScale;
  late final Animation<double> _textFade;
  late final Animation<Offset> _textSlide;
  late final Animation<double> _illustrationFade;
  late final Animation<double> _footerFade;

  bool _hasNavigated = false;
  bool _started = false;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1800),
    )..repeat(reverse: true);

    _entranceController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1800),
    );

    _logoFade = CurvedAnimation(
      parent: _entranceController,
      curve: const Interval(0.0, 0.50, curve: Curves.easeOutCubic),
    );
    _logoScale = Tween<double>(begin: 0.84, end: 1.0).animate(
      CurvedAnimation(
        parent: _entranceController,
        curve: const Interval(0.0, 0.50, curve: Curves.easeOutBack),
      ),
    );

    _textFade = CurvedAnimation(
      parent: _entranceController,
      curve: const Interval(0.0, 0.65, curve: Curves.easeOutCubic),
    );
    _textSlide = Tween<Offset>(
      begin: const Offset(0, 0.15),
      end: Offset.zero,
    ).animate(
      CurvedAnimation(
        parent: _entranceController,
        curve: const Interval(0.0, 0.65, curve: Curves.easeOutCubic),
      ),
    );

    _illustrationFade = CurvedAnimation(
      parent: _entranceController,
      curve: const Interval(0.40, 0.85, curve: Curves.easeOutCubic),
    );

    _footerFade = CurvedAnimation(
      parent: _entranceController,
      curve: const Interval(0.55, 0.95, curve: Curves.easeOutCubic),
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _runSequenceAndNavigate();
      }
    });
  }

  Future<void> _runSequenceAndNavigate() async {
    final reducedMotion = AppMotion.isReducedMotion(context);
    final initFuture = Future.wait<void>(<Future<void>>[
      ref.read(appSessionProvider.notifier).initialize(),
      ref.read(consentProvider.notifier).hydrate(),
    ]);

    if (reducedMotion) {
      _entranceController.value = 1.0;
      await Future.wait<void>(<Future<void>>[
        initFuture,
        Future<void>.delayed(const Duration(milliseconds: 1000)),
      ]);
    } else {
      await Future.wait<void>(<Future<void>>[
        initFuture,
        _entranceController.forward().orCancel.catchError((_) {}),
        Future<void>.delayed(const Duration(milliseconds: 800)),
      ]);
    }

    if (!mounted || _hasNavigated) return;
    _hasNavigated = true;

    final session = ref.read(appSessionProvider);
    if (!session.onboardingCompleted || !session.signedIn) {
      context.go(AppRoutes.onboarding);
    } else if (!session.consentCompleted) {
      context.go(AppRoutes.consent);
    } else {
      context.go(AppRoutes.home);
    }
  }

  @override
  void dispose() {
    _pulseController.dispose();
    _entranceController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const creamBg = Color(0xFFFAF7F2);
    const brandNavy = Color(0xFF0F2B5C);
    final reducedMotion = AppMotion.isReducedMotion(context);

    return Scaffold(
      backgroundColor: creamBg,
      body: SafeArea(
        child: Column(
          children: <Widget>[
            // Comfortable top spacing lowering the logo & wordmark
            const SizedBox(height: 52),

            // Brand Identity Section (Logo + Wordmark + Subtitle in Inter font)
            Semantics(
              label: 'NIDHARA',
              container: true,
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: <Widget>[
                    // Animated Staggered Logo Reveal
                    FadeTransition(
                      opacity: reducedMotion
                          ? const AlwaysStoppedAnimation<double>(1)
                          : _logoFade,
                      child: ScaleTransition(
                        scale: reducedMotion
                            ? const AlwaysStoppedAnimation<double>(1)
                            : _logoScale,
                        child: const NidharaLogoMark(size: 144),
                      ),
                    ),
                    const SizedBox(height: 12),

                    // Animated Staggered Brand Text Reveal
                    FadeTransition(
                      opacity: reducedMotion
                          ? const AlwaysStoppedAnimation<double>(1)
                          : _textFade,
                      child: SlideTransition(
                        position: reducedMotion
                            ? const AlwaysStoppedAnimation<Offset>(Offset.zero)
                            : _textSlide,
                        child: const Column(
                          mainAxisSize: MainAxisSize.min,
                          children: <Widget>[
                            Text(
                              'Nidhara',
                              style: TextStyle(
                                fontFamily: 'Inter',
                                fontSize: 36,
                                fontWeight: FontWeight.w800,
                                color: brandNavy,
                                letterSpacing: -0.5,
                                height: 1.0,
                              ),
                            ),
                            SizedBox(height: 8),
                            Text(
                              'Your Business. Our Support.',
                              style: TextStyle(
                                fontFamily: 'Inter',
                                fontSize: 16,
                                fontWeight: FontWeight.w600,
                                color: brandNavy,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),

            // Animated Rural Entrepreneurship Ecosystem Illustration
            Expanded(
              child: FadeTransition(
                opacity: reducedMotion
                    ? const AlwaysStoppedAnimation<double>(1)
                    : _illustrationFade,
                child: Stack(
                  alignment: Alignment.bottomCenter,
                  children: <Widget>[
                    // Rolling Sage Background Hills & Ecosystem Scene
                    Positioned.fill(
                      child: CustomPaint(
                        painter: _RuralEcosystemPainter(),
                      ),
                    ),
                    // Upward Sweeping Foreground Curve (#FAF7F2)
                    Positioned(
                      bottom: -2,
                      left: 0,
                      right: 0,
                      height: 36,
                      child: Container(
                        decoration: const BoxDecoration(
                          color: creamBg,
                          borderRadius: BorderRadius.vertical(
                            top: Radius.elliptical(300, 40),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),

            // Animated Footer Status Section (Motto + Capsule Loading Indicator)
            FadeTransition(
              opacity: reducedMotion
                  ? const AlwaysStoppedAnimation<double>(1)
                  : _footerFade,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(32, 8, 32, 28),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: <Widget>[
                    // Core Pillars Motto: Dream • Plan • Grow in Inter font
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: <Widget>[
                        const Text(
                          'Dream',
                          style: TextStyle(
                            fontFamily: 'Inter',
                            fontSize: 16,
                            fontWeight: FontWeight.w600,
                            color: brandNavy,
                          ),
                        ),
                        const Padding(
                          padding: EdgeInsets.symmetric(horizontal: 12),
                          child: CircleAvatar(
                            radius: 3,
                            backgroundColor: Color(0x9994A3B8),
                          ),
                        ),
                        const Text(
                          'Plan',
                          style: TextStyle(
                            fontFamily: 'Inter',
                            fontSize: 16,
                            fontWeight: FontWeight.w600,
                            color: brandNavy,
                          ),
                        ),
                        const Padding(
                          padding: EdgeInsets.symmetric(horizontal: 12),
                          child: CircleAvatar(
                            radius: 3,
                            backgroundColor: Color(0x9994A3B8),
                          ),
                        ),
                        const Text(
                          'Grow',
                          style: TextStyle(
                            fontFamily: 'Inter',
                            fontSize: 16,
                            fontWeight: FontWeight.w600,
                            color: brandNavy,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 20),

                    // Modern Capsule Loading Bar (96x6dp)
                    SizedBox(
                      width: 96,
                      height: 6,
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(9999),
                        child: Container(
                          color: const Color(0xFFE2E8F0),
                          child: AnimatedBuilder(
                            animation: _pulseController,
                            builder: (context, _) {
                              final opacity =
                                  0.5 + (0.5 * _pulseController.value);
                              return FractionallySizedBox(
                                alignment: Alignment.centerLeft,
                                widthFactor: 1.0,
                                child: Container(
                                  decoration: BoxDecoration(
                                    borderRadius: BorderRadius.circular(9999),
                                    gradient: LinearGradient(
                                      colors: <Color>[
                                        const Color(0xFFBFDBFE)
                                            .withValues(alpha: opacity),
                                        brandNavy.withValues(alpha: opacity),
                                        const Color(0xFF1E3E75)
                                            .withValues(alpha: opacity),
                                      ],
                                    ),
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Custom Painter drawing the rolling sage green hills & rural entrepreneur vector artwork.
class _RuralEcosystemPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;

    // 1. Sage Green Rolling Hills Background
    final hillPaint1 = Paint()..color = const Color(0xFFE8F4EE);
    final hillPath1 = Path()
      ..moveTo(0, h * 0.40)
      ..quadraticBezierTo(w * 0.35, h * 0.25, w * 0.65, h * 0.32)
      ..quadraticBezierTo(w * 0.85, h * 0.36, w, h * 0.30)
      ..lineTo(w, h)
      ..lineTo(0, h)
      ..close();
    canvas.drawPath(hillPath1, hillPaint1);

    final hillPaint2 = Paint()..color = const Color(0xFFD3EADF);
    final hillPath2 = Path()
      ..moveTo(0, h * 0.52)
      ..quadraticBezierTo(w * 0.30, h * 0.38, w * 0.70, h * 0.46)
      ..quadraticBezierTo(w * 0.88, h * 0.50, w, h * 0.42)
      ..lineTo(w, h)
      ..lineTo(0, h)
      ..close();
    canvas.drawPath(hillPath2, hillPaint2);

    final hillPaint3 = Paint()..color = const Color(0xFFC1E2D0);
    final hillPath3 = Path()
      ..moveTo(0, h * 0.64)
      ..quadraticBezierTo(w * 0.40, h * 0.54, w * 0.75, h * 0.59)
      ..quadraticBezierTo(w * 0.90, h * 0.62, w, h * 0.56)
      ..lineTo(w, h)
      ..lineTo(0, h)
      ..close();
    canvas.drawPath(hillPath3, hillPaint3);

    // Scaling vector content inside a 380x260 viewport area
    canvas.save();
    final scale = (w / 380.0).clamp(0.6, 1.4);
    final translateY = (h - (260 * scale)).clamp(0.0, h);
    canvas.translate((w - (380 * scale)) / 2, translateY);
    canvas.scale(scale, scale);

    // Trees
    final treePaint1 = Paint()..color = const Color(0xFF3BA656);
    canvas.drawOval(
      Rect.fromCenter(center: const Offset(60, 155), width: 70, height: 60),
      treePaint1,
    );
    final treePaint2 = Paint()..color = const Color(0xFF4BBA66);
    canvas.drawOval(
      Rect.fromCenter(center: const Offset(45, 145), width: 50, height: 44),
      treePaint2,
    );
    final trunkPaint = Paint()..color = const Color(0xFF7C5835);
    canvas.drawRect(const Rect.fromLTWH(58, 175, 5, 45), trunkPaint);

    // Sparkle Star Accent (#F8C423)
    final starPaint = Paint()..color = const Color(0xFFF8C423);
    final starPath = Path()
      ..moveTo(125, 174)
      ..lineTo(127.5, 168)
      ..lineTo(130, 174)
      ..lineTo(136, 176.5)
      ..lineTo(130, 179)
      ..lineTo(127.5, 185)
      ..lineTo(125, 179)
      ..lineTo(119, 176.5)
      ..close();
    canvas.drawPath(starPath, starPaint);

    // Village Shed / Dairy Unit
    final shedPaint = Paint()..color = const Color(0xFFD0E3EA);
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        const Rect.fromLTWH(165, 172, 75, 50),
        const Radius.circular(3),
      ),
      shedPaint,
    );
    final roofPaint = Paint()..color = const Color(0xFF3D7BA8);
    final roofPath = Path()
      ..moveTo(160, 174)
      ..lineTo(202, 158)
      ..lineTo(245, 174)
      ..close();
    canvas.drawPath(roofPath, roofPaint);
    final doorPaint = Paint()..color = const Color(0xFF608298);
    canvas.drawRect(const Rect.fromLTWH(195, 185, 22, 37), doorPaint);

    // Entrepreneur 1: Tailor Lady with Sewing Machine
    final sareePaint = Paint()..color = const Color(0xFF931D71);
    final sareePath = Path()
      ..moveTo(72, 190)
      ..lineTo(90, 190)
      ..lineTo(93, 235)
      ..lineTo(68, 235)
      ..close();
    canvas.drawPath(sareePath, sareePaint);
    final blousePaint = Paint()..color = const Color(0xFFECA227);
    canvas.drawOval(
      Rect.fromCenter(center: const Offset(78, 180), width: 22, height: 28),
      blousePaint,
    );
    final hairPaint = Paint()..color = const Color(0xFF1C1815);
    canvas.drawCircle(const Offset(75, 167), 7, hairPaint);
    final tablePaint = Paint()..color = const Color(0xFF8D4C27);
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        const Rect.fromLTWH(68, 194, 70, 7),
        const Radius.circular(2),
      ),
      tablePaint,
    );
    final machinePaint = Paint()..color = const Color(0xFF1C212D);
    final machinePath = Path()
      ..moveTo(88, 194)
      ..lineTo(88, 184)
      ..quadraticBezierTo(88, 178, 98, 178)
      ..lineTo(108, 178)
      ..quadraticBezierTo(113, 178, 114, 186)
      ..lineTo(114, 194)
      ..close();
    canvas.drawPath(machinePath, machinePaint);
    final fabricPaint = Paint()..color = const Color(0xFFE84393);
    final fabricPath = Path()
      ..moveTo(96, 194)
      ..quadraticBezierTo(105, 192, 118, 194)
      ..lineTo(125, 210)
      ..quadraticBezierTo(128, 226, 122, 235)
      ..lineTo(106, 235)
      ..close();
    canvas.drawPath(fabricPath, fabricPaint);

    // Dairy Scene: Cow & Milk Cans
    final cowPaint = Paint()..color = Colors.white;
    canvas.drawOval(
      Rect.fromCenter(center: const Offset(172, 204), width: 48, height: 30),
      cowPaint,
    );
    final spotPaint = Paint()..color = const Color(0xFF1A202C);
    final spotPath = Path()
      ..moveTo(165, 193)
      ..quadraticBezierTo(175, 192, 173, 203)
      ..quadraticBezierTo(162, 208, 165, 193)
      ..close();
    canvas.drawPath(spotPath, spotPaint);
    final headPaint = Paint()..color = Colors.white;
    canvas.drawOval(
      Rect.fromCenter(center: const Offset(198, 195), width: 16, height: 14),
      headPaint,
    );
    final canPaint = Paint()..color = const Color(0xFFD3DFEE);
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        const Rect.fromLTWH(217, 201, 16, 25),
        const Radius.circular(4),
      ),
      canPaint,
    );

    // Welder Scene: Workshop Canopy, Welder & Golden Spark Explosion
    final canopyPaint = Paint()
      ..color = const Color(0xFF334E68)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.5;
    final canopyPath = Path()
      ..moveTo(252, 230)
      ..lineTo(252, 148)
      ..lineTo(290, 130)
      ..lineTo(335, 150)
      ..lineTo(335, 230);
    canvas.drawPath(canopyPath, canopyPaint);
    final benchPaint = Paint()..color = const Color(0xFF486581);
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        const Rect.fromLTWH(265, 200, 65, 35),
        const Radius.circular(2),
      ),
      benchPaint,
    );
    final apronPaint = Paint()..color = const Color(0xFF995D3F);
    canvas.drawRect(const Rect.fromLTWH(251, 180, 15, 32), apronPaint);
    final helmetPaint = Paint()..color = const Color(0xFF1F2937);
    canvas.drawCircle(const Offset(260, 165), 7.5, helmetPaint);

    // Golden Spark & Glow Explosion
    final glowPaint1 = Paint()..color = const Color(0x59FBBF24);
    canvas.drawCircle(const Offset(286, 199), 14, glowPaint1);
    final glowPaint2 = Paint()..color = const Color(0xB3FDE047);
    canvas.drawCircle(const Offset(286, 199), 7, glowPaint2);
    final glowCenter = Paint()..color = Colors.white;
    canvas.drawCircle(const Offset(286, 199), 3, glowCenter);

    final sparkPaint = Paint()
      ..color = const Color(0xFFF59E0B)
      ..strokeWidth = 1.8
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(286, 199), const Offset(293, 193), sparkPaint);
    canvas.drawLine(const Offset(286, 199), const Offset(295, 203), sparkPaint);
    canvas.drawLine(const Offset(286, 199), const Offset(280, 205), sparkPaint);

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
