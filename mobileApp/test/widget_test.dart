import 'package:flutter_test/flutter_test.dart';
import 'package:nidhara/app/nidhara_app.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

void main() {
  testWidgets('NidharaApp renders Splash screen cleanly', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: NidharaApp()));
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.text('NIDHARA'), findsOneWidget);
    expect(find.text('Your Business. Our Support.'), findsOneWidget);

    // Let splash timer complete cleanly inside test zone
    await tester.pump(const Duration(seconds: 2));
    await tester.pump(const Duration(milliseconds: 300));
  });
}
