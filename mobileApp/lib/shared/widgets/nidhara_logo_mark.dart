import 'package:flutter/material.dart';

import '../../app/theme/app_colors.dart';

/// Authentic NIDHARA brand mark: Brand Navy 'N' with Sunrise Orange sun
/// and Leaf Green leaf, rendered natively via CustomPainter.
class NidharaLogoMark extends StatelessWidget {
  const NidharaLogoMark({
    super.key,
    this.size = 44,
    this.showBackground = false,
  });

  final double size;
  final bool showBackground;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'NIDHARA brand mark',
      child: Container(
        width: size,
        height: size,
        decoration: showBackground
            ? BoxDecoration(
                color: AppColors.subtleMintSurface,
                borderRadius: BorderRadius.circular(size * 0.28),
              )
            : null,
        padding: showBackground ? EdgeInsets.all(size * 0.14) : EdgeInsets.zero,
        child: CustomPaint(
          size: Size.square(size),
          painter: _NidharaLogoPainter(),
        ),
      ),
    );
  }
}

class _NidharaLogoPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;

    // 1. Sunrise Orange sun circle above the 'N'
    final sunPaint = Paint()
      ..color = AppColors.sunriseOrange
      ..style = PaintingStyle.fill;
    canvas.drawCircle(Offset(w * 0.50, h * 0.20), w * 0.13, sunPaint);

    // 2. Brand Navy stylized 'N'
    final nPaint = Paint()
      ..color = AppColors.brandNavy
      ..style = PaintingStyle.stroke
      ..strokeWidth = w * 0.17
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final nPath = Path()
      ..moveTo(w * 0.22, h * 0.80)
      ..lineTo(w * 0.22, h * 0.34)
      ..lineTo(w * 0.68, h * 0.80)
      ..lineTo(w * 0.68, h * 0.34);
    canvas.drawPath(nPath, nPaint);

    // 3. Leaf Green organic leaf on the bottom-right
    final leafPaint = Paint()
      ..color = AppColors.leafGreen
      ..style = PaintingStyle.fill;

    final leafPath = Path()
      ..moveTo(w * 0.58, h * 0.82)
      ..quadraticBezierTo(w * 0.62, h * 0.44, w * 0.94, h * 0.38)
      ..quadraticBezierTo(w * 0.90, h * 0.74, w * 0.58, h * 0.82)
      ..close();
    canvas.drawPath(leafPath, leafPaint);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
