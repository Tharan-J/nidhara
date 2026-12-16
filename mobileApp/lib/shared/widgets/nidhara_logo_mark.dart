import 'package:flutter/material.dart';

import '../../app/theme/app_colors.dart';

/// Authentic NIDHARA brand logo vector matching design/loading/code.html.
///
/// Features the Sunrise Orange sun circle (#FF8C00), Deep Navy N mark (#0E2B5C),
/// and Dual Vibrant Green Leaves (#38B43F & #58C847).
class NidharaLogoMark extends StatelessWidget {
  const NidharaLogoMark({
    super.key,
    this.size = 144,
    this.showBackground = false,
  });

  final double size;
  final bool showBackground;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'NIDHARA',
      container: true,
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
    final scale = size.width / 150.0;
    canvas.save();
    canvas.scale(scale, scale);

    // 1. Sunrise Orange Circle (cx: 76, cy: 30, r: 14)
    final sunPaint = Paint()
      ..color = const Color(0xFFFF8C00)
      ..style = PaintingStyle.fill;
    canvas.drawCircle(const Offset(76, 30), 14, sunPaint);

    // 2. Stylized Deep Navy "N"
    final nPaint1 = Paint()
      ..color = const Color(0xFF0D2E65)
      ..style = PaintingStyle.fill;
    final nPath1 = Path()
      ..moveTo(42, 36)
      ..cubicTo(42, 32.6863, 44.6863, 30, 48, 30)
      ..cubicTo(51.3137, 30, 54, 32.6863, 54, 36)
      ..lineTo(54, 74.8)
      ..lineTo(79.8, 45.4)
      ..cubicTo(81.8, 43.1, 84.7, 41.8, 87.7, 41.8)
      ..cubicTo(92.2, 41.8, 95.8, 45.4, 95.8, 49.9)
      ..lineTo(95.8, 82)
      ..cubicTo(95.8, 84.8, 94.2, 87.4, 91.6, 88.6)
      ..cubicTo(89, 89.8, 86, 89.4, 83.8, 87.6)
      ..lineTo(54, 62.4)
      ..lineTo(54, 84)
      ..cubicTo(54, 87.3137, 51.3137, 90, 48, 90)
      ..cubicTo(44.6863, 90, 42, 87.3137, 42, 84)
      ..close();
    canvas.drawPath(nPath1, nPaint1);

    final nPaint2 = Paint()
      ..color = const Color(0xFF0E2B5C)
      ..style = PaintingStyle.fill;
    final nPath2 = Path()
      ..moveTo(43, 36)
      ..cubicTo(43, 32.6863, 45.6863, 30, 49, 30)
      ..lineTo(51, 30)
      ..cubicTo(54.3137, 30, 57, 32.6863, 57, 36)
      ..lineTo(57, 62)
      ..lineTo(82.2, 33.3)
      ..cubicTo(84.3, 30.9, 87.3, 29.5, 90.6, 29.5)
      ..cubicTo(96.9, 29.5, 102, 34.6, 102, 40.9)
      ..lineTo(102, 84)
      ..cubicTo(102, 87.3137, 99.3137, 90, 96, 90)
      ..cubicTo(92.6863, 90, 90, 87.3137, 90, 84)
      ..lineTo(90, 56.5)
      ..lineTo(63.5, 87.4)
      ..cubicTo(61.3, 90, 58, 91.5, 54.5, 91.5)
      ..cubicTo(48.1, 91.5, 43, 86.4, 43, 80.1)
      ..close();
    canvas.drawPath(nPath2, nPaint2);

    // 3. Inner Leaf Green Accent (#38B43F)
    final leafPaint1 = Paint()
      ..color = const Color(0xFF38B43F)
      ..style = PaintingStyle.fill;
    final leafPath1 = Path()
      ..moveTo(85, 84)
      ..cubicTo(85, 64, 100, 48, 116, 43)
      ..cubicTo(116.5, 55, 111, 75, 97, 86)
      ..cubicTo(93.5, 88.8, 89.2, 87.5, 85, 84)
      ..close();
    canvas.drawPath(leafPath1, leafPaint1);

    // 4. Outer Leaf Green Accent (#58C847)
    final leafPaint2 = Paint()
      ..color = const Color(0xFF58C847)
      ..style = PaintingStyle.fill;
    final leafPath2 = Path()
      ..moveTo(96, 66)
      ..cubicTo(104, 53, 118, 42, 128, 41)
      ..cubicTo(128.5, 52, 120, 72, 105, 80)
      ..cubicTo(101.5, 82, 98, 77, 96, 66)
      ..close();
    canvas.drawPath(leafPath2, leafPaint2);

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
