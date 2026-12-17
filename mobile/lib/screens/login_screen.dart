import 'package:flutter/material.dart';
import '../main.dart';
import 'home_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  String? _error;

  Future<void> _login([String? email, String? password]) async {
    setState(() { _busy = true; _error = null; });
    try {
      await api.login(email ?? _email.text.trim(), password ?? _password.text);
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
          MaterialPageRoute(builder: (_) => const HomeScreen()));
    } catch (e) {
      setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            colors: [Color(0xFF042F2E), Color(0xFF0D9488)],
            begin: Alignment.topLeft, end: Alignment.bottomRight),
        ),
        child: Center(child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Card(child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Text('🌿', style: TextStyle(fontSize: 44)),
              Text('Savemom', style: Theme.of(context).textTheme.headlineMedium),
              const Text('Employee Management & Wellness'),
              const SizedBox(height: 20),
              if (_error != null) ...[
                Text(_error!, style: const TextStyle(color: Colors.red)),
                const SizedBox(height: 12),
              ],
              TextField(controller: _email, keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Email', border: OutlineInputBorder())),
              const SizedBox(height: 12),
              TextField(controller: _password, obscureText: true,
                  decoration: const InputDecoration(labelText: 'Password', border: OutlineInputBorder())),
              const SizedBox(height: 18),
              SizedBox(width: double.infinity, child: FilledButton(
                onPressed: _busy ? null : () => _login(),
                child: Text(_busy ? 'Signing in…' : 'Sign in'))),
              const SizedBox(height: 16),
              const Text('Seeded demo account', style: TextStyle(color: Colors.grey)),
              TextButton(
                onPressed: _busy ? null : () => _login('employee@acme.example', 'Employee@123'),
                child: const Text('employee@acme.example')),
            ]),
          )),
        )),
      ),
    );
  }
}
