import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../data/health_client.dart';

final appConfigProvider = Provider<AppConfig>(
  (ref) => AppConfig.fromEnvironment(),
);

final dioProvider = Provider<Dio>((ref) => Dio());

final healthClientProvider = Provider<HealthClient>((ref) {
  return HealthClient(
    dio: ref.watch(dioProvider),
    config: ref.watch(appConfigProvider),
  );
});

final healthProvider = FutureProvider<Map<String, dynamic>>((ref) {
  return ref.watch(healthClientProvider).getHealth();
});
