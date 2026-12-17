import 'package:flutter/material.dart';
import 'services/api_service.dart';
import 'screens/home_screen.dart';
import 'screens/login_screen.dart';

final api = ApiService();

/// Savemom Employee App — attendance, leave, permissions, wellness, awards.
/// Design tokens mirror design/DESIGN_SYSTEM.md (teal wellness palette).
void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await api.restore();
  runApp(const SavemomApp());
}

class SavemomApp extends StatelessWidget {
  const SavemomApp({super.key});
  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Savemom Employee',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF0D9488),
          primary: const Color(0xFF0D9488),
          surface: const Color(0xFFF0FDFA),
        ),
        cardTheme: CardThemeData(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          elevation: 1,
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            padding: const EdgeInsets.symmetric(vertical: 14),
          ),
        ),
      ),
      home: api.isLoggedIn ? const HomeScreen() : const LoginScreen(),
    );
  }
}

/// Shared async loader with loading / empty / error states (design-system states).
class AsyncView extends StatelessWidget {
  final Future<dynamic> future;
  final Widget Function(dynamic data) builder;
  const AsyncView({super.key, required this.future, required this.builder});
  @override
  Widget build(BuildContext context) {
    return FutureBuilder<dynamic>(
      future: future,
      builder: (context, snap) {
        if (snap.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return Center(child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Icon(Icons.cloud_off, size: 48, color: Colors.redAccent),
              const SizedBox(height: 12),
              Text('${snap.error}', textAlign: TextAlign.center),
            ]),
          ));
        }
        return builder(snap.data);
      },
    );
  }
}

void showMsg(BuildContext context, String msg) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
