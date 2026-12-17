import 'package:flutter_test/flutter_test.dart';
import 'package:savemom_employee_app/services/api_service.dart';

void main() {
  test('API base URL defaults to Android emulator host', () {
    expect(ApiService.baseUrl, contains('8000'));
  });
}
