import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shortest_route_planner/app/app.dart';
import 'package:shortest_route_planner/features/health/presentation/health_provider.dart';

void main() {
  testWidgets('application starts on home screen', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          healthProvider.overrideWith(
            (ref) async => {
              'status': 'ok',
              'service': 'API',
              'version': '0.1.0',
            },
          ),
        ],
        child: const ShortestRoutePlannerApp(),
      ),
    );
    await tester.pump();
    expect(find.text('Shortest Route Planner'), findsOneWidget);
  });
}
