import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:nidhara/app/nidhara_app.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('End-to-end Tamil demo workflow', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: NidharaApp()));
    await tester.pump(const Duration(seconds: 2));
    await tester.pumpAndSettle();

    // Launch instant Tamil hackathon demo from Language screen
    final demoFinder = find.text('Try Instant Hackathon Demo (தமிழ்)');
    expect(demoFinder, findsOneWidget);
    await tester.tap(demoFinder);
    await tester.pumpAndSettle();

    // Verify Tamil Home dashboard
    expect(find.text('Sri Lakshmi Tailoring'), findsOneWidget);
    expect(find.text('இப்போது பேசுங்கள்'), findsOneWidget);

    // Open Voice Assistant and record ₹5,000 Tamil sale
    await tester.tap(find.text('இப்போது பேசுங்கள்'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு'));
    await tester.pumpAndSettle();

    expect(find.text('₹5,000'), findsOneWidget);
    await tester.tap(find.text('உறுதிப்படுத்து'));
    await tester.pumpAndSettle();

    // Close voice screen and inspect Schemes tab
    await tester.tap(find.text('முடி'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('திட்டங்கள்'));
    await tester.pumpAndSettle();
    expect(find.text('Pradhan Mantri MUDRA Yojana (PMMY)'), findsOneWidget);
  });
}
