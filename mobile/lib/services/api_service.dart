import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

/// API client mirroring the FastAPI backend contract.
/// Base URL is compile-time configurable:
///   flutter build apk --dart-define=API_URL=https://api.example.com
class ApiService {
  static const String baseUrl = String.fromEnvironment('API_URL',
      defaultValue: 'http://10.0.2.2:8000'); // Android emulator -> host localhost
  String? _token;
  Map<String, dynamic>? user;

  Future<void> restore() async {
    final prefs = await SharedPreferences.getInstance();
    _token = prefs.getString('access_token');
    final u = prefs.getString('user');
    if (u != null) user = jsonDecode(u) as Map<String, dynamic>;
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (_token != null) 'Authorization': 'Bearer $_token',
      };

  Future<dynamic> _send(String method, String path, [Map<String, dynamic>? body]) async {
    final uri = Uri.parse('$baseUrl$path');
    final res = method == 'GET'
        ? await http.get(uri, headers: _headers)
        : await http.post(uri, headers: _headers, body: jsonEncode(body ?? {}));
    final data = res.body.isEmpty ? null : jsonDecode(res.body);
    if (res.statusCode >= 400) {
      throw Exception((data is Map && data['detail'] != null)
          ? data['detail'].toString()
          : 'HTTP ${res.statusCode}');
    }
    return data;
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final data = await _send('POST', '/auth/login', {'email': email, 'password': password});
    _token = data['access_token'] as String;
    user = data['user'] as Map<String, dynamic>;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('access_token', _token!);
    await prefs.setString('refresh_token', data['refresh_token'] as String);
    await prefs.setString('user', jsonEncode(user));
    return user!;
  }

  Future<void> logout() async {
    try { await _send('POST', '/auth/logout'); } catch (_) {}
    _token = null; user = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.clear();
  }

  bool get isLoggedIn => _token != null;

  // Dashboard / profile
  Future<dynamic> dashboard() => _send('GET', '/dashboard');
  Future<dynamic> me() => _send('GET', '/auth/me');
  Future<dynamic> notifications() => _send('GET', '/notifications?size=50');
  Future<dynamic> markRead(int id) => _send('POST', '/notifications/$id/read');

  // Attendance
  Future<dynamic> checkIn() => _send('POST', '/attendance/check-in');
  Future<dynamic> checkOut() => _send('POST', '/attendance/check-out');
  Future<dynamic> attendanceHistory() => _send('GET', '/attendance?size=60');

  // Leave & permissions
  Future<dynamic> leaveBalances() => _send('GET', '/leave/balances');
  Future<dynamic> myLeave() => _send('GET', '/leave?size=50');
  Future<dynamic> applyLeave(Map<String, dynamic> body) => _send('POST', '/leave', body);
  Future<dynamic> cancelLeave(int id) => _send('POST', '/leave/$id/cancel');
  Future<dynamic> myPermissions() => _send('GET', '/permissions?size=50');
  Future<dynamic> applyPermission(Map<String, dynamic> body) => _send('POST', '/permissions', body);

  // Wellness — source distinguishes auto (wearable/health) vs manual entry
  Future<dynamic> wellnessDashboard() => _send('GET', '/wellness/dashboard');
  Future<dynamic> wellnessHistory() => _send('GET', '/wellness/history');
  Future<dynamic> logWellness(Map<String, dynamic> body) => _send('POST', '/wellness/logs', body);
  Future<dynamic> challenges() => _send('GET', '/challenges');
  Future<dynamic> joinChallenge(int id) => _send('POST', '/challenges/$id/join');
  Future<dynamic> leaderboard() => _send('GET', '/leaderboard');

  // Awards
  Future<dynamic> myAwards() => _send('GET', '/awards/mine');
}
