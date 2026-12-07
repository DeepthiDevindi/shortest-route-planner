import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shortest_route_planner/core/config/app_config.dart';
import 'package:shortest_route_planner/features/health/data/health_client.dart';

class _MockAdapter implements HttpClientAdapter {
  _MockAdapter({required this.statusCode, required this.body});

  final int statusCode;
  final Map<String, dynamic> body;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    if (statusCode >= 400) {
      throw DioException(
        requestOptions: options,
        type: DioExceptionType.connectionError,
      );
    }
    return ResponseBody.fromString(
      jsonEncode(body),
      statusCode,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

void main() {
  test('health client parses successful response', () async {
    final dio = Dio()
      ..httpClientAdapter = _MockAdapter(
        statusCode: 200,
        body: {'status': 'ok', 'service': 'API', 'version': '0.1.0'},
      );
    final client = HealthClient(
      dio: dio,
      config: const AppConfig(
        backendBaseUrl: 'http://test',
        requestTimeout: Duration(seconds: 5),
      ),
    );
    expect((await client.getHealth())['status'], 'ok');
  });

  test('health client reports connection failures', () async {
    final dio = Dio()
      ..httpClientAdapter = _MockAdapter(
        statusCode: 503,
        body: {'error': 'unavailable'},
      );
    final client = HealthClient(
      dio: dio,
      config: const AppConfig(
        backendBaseUrl: 'http://test',
        requestTimeout: Duration(seconds: 5),
      ),
    );
    await expectLater(client.getHealth(), throwsA(isA<Exception>()));
  });
}
