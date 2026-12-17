import 'package:flutter/material.dart';
import '../main.dart';
import 'login_screen.dart';
import 'wellness_screen.dart';
import 'requests_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  @override
  Widget build(BuildContext context) {
    final pages = [
      const DashboardTab(),
      const AttendanceTab(),
      const RequestsScreen(),
      const WellnessScreen(),
      const AwardsTab(),
      const ProfileTab(),
    ];
    return Scaffold(
      appBar: AppBar(title: const Text('🌿 Savemom')),
      body: pages[_tab],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.schedule), label: 'Attendance'),
          NavigationDestination(icon: Icon(Icons.event_note), label: 'Leave'),
          NavigationDestination(icon: Icon(Icons.favorite), label: 'Wellness'),
          NavigationDestination(icon: Icon(Icons.emoji_events), label: 'Awards'),
          NavigationDestination(icon: Icon(Icons.person), label: 'Profile'),
        ],
      ),
    );
  }
}

class DashboardTab extends StatefulWidget {
  const DashboardTab({super.key});
  @override
  State<DashboardTab> createState() => _DashboardTabState();
}

class _DashboardTabState extends State<DashboardTab> {
  late Future<dynamic> _future = api.dashboard();
  void _reload() => setState(() => _future = api.dashboard());

  Future<void> _act(Future<dynamic> Function() fn) async {
    try { await fn(); if (mounted) showMsg(context, 'Done'); }
    catch (e) { if (mounted) showMsg(context, '$e'); }
    _reload();
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: AsyncView(future: _future, builder: (data) {
        final att = data['today_attendance'] as Map<String, dynamic>?;
        final balances = (data['leave_balances'] as List).cast<Map<String, dynamic>>();
        return ListView(padding: const EdgeInsets.all(16), children: [
          Text('Welcome, ${api.user?['full_name'] ?? ''}',
              style: Theme.of(context).textTheme.headlineSmall),
          Text('${api.user?['designation']} · ${api.user?['department']}'),
          const SizedBox(height: 16),
          Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
            crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text("Today's attendance", style: TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              Text(att == null ? 'Not checked in yet'
                  : 'Status: ${att['status']}${att['hours'] != null ? ' · ${att['hours']}h' : ''}'),
              const SizedBox(height: 12),
              if (att?['check_in'] == null)
                FilledButton(onPressed: () => _act(api.checkIn), child: const Text('Check in')),
              if (att?['check_in'] != null && att?['check_out'] == null)
                FilledButton(onPressed: () => _act(api.checkOut), child: const Text('Check out')),
            ]))),
          Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
            crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Leave balances', style: TextStyle(fontWeight: FontWeight.bold)),
              ...balances.map((b) => ListTile(
                    title: Text('${b['leave_type']}'),
                    trailing: Text('${b['available']} / ${b['annual_days']} days'))),
            ]))),
          Card(child: ListTile(
            leading: const Icon(Icons.stars, color: Colors.amber),
            title: Text('${api.user?['points']} wellness points'),
            subtitle: Text('🔥 ${api.user?['streak_days']}-day streak · '
                '${data['unread_notifications']} unread notifications'),
          )),
          ...((data['announcements'] as List).cast<Map<String, dynamic>>()).map((a) =>
              Card(child: ListTile(
                leading: const Icon(Icons.campaign),
                title: Text('${a['title']}'), subtitle: Text('${a['body']}')))),
          ...((data['upcoming_holidays'] as List).cast<Map<String, dynamic>>()).map((h) =>
              Card(child: ListTile(
                leading: const Icon(Icons.celebration),
                title: Text('${h['name']}'), subtitle: Text('${h['date']}')))),
        ]);
      }),
    );
  }
}

class AttendanceTab extends StatelessWidget {
  const AttendanceTab({super.key});
  @override
  Widget build(BuildContext context) {
    return AsyncView(future: api.attendanceHistory(), builder: (data) {
      final items = (data['items'] as List).cast<Map<String, dynamic>>();
      if (items.isEmpty) return const Center(child: Text('No attendance records yet.'));
      return ListView(padding: const EdgeInsets.all(16), children: [
        Text('Total hours: ${data['total_hours']}',
            style: Theme.of(context).textTheme.titleMedium),
        ...items.map((a) => Card(child: ListTile(
              leading: Icon(a['status'] == 'late' ? Icons.watch_later : Icons.check_circle,
                  color: a['status'] == 'late' ? Colors.orange : Colors.teal),
              title: Text('${a['work_date']} · ${a['status']}'),
              subtitle: Text('In: ${a['check_in'] ?? '—'}\nOut: ${a['check_out'] ?? '—'}'),
              trailing: Text(a['hours'] != null ? '${a['hours']}h' : ''),
            ))),
      ]);
    });
  }
}

class AwardsTab extends StatelessWidget {
  const AwardsTab({super.key});
  static const medal = {'silver': '🥈', 'gold': '🥇', 'diamond': '💎', 'custom': '🏅'};
  @override
  Widget build(BuildContext context) {
    return AsyncView(future: api.myAwards(), builder: (data) {
      final awards = (data['awards'] as List).cast<Map<String, dynamic>>();
      final progress = (data['progress_to_next'] as List).cast<Map<String, dynamic>>();
      return ListView(padding: const EdgeInsets.all(16), children: [
        Text('${data['points']} points · 🔥 ${data['streak_days']}-day streak',
            style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        if (awards.isEmpty)
          const Card(child: Padding(padding: EdgeInsets.all(16),
              child: Text('No awards yet — hit your wellness goals to earn Silver, Gold and Diamond.'))),
        ...awards.map((a) => Card(child: ListTile(
              leading: Text(medal[a['tier']] ?? '🏅', style: const TextStyle(fontSize: 32)),
              title: Text('${a['rule']}'),
              subtitle: Text('${a['tier']} · +${a['points']} pts · ${a['period_key']} · ${a['issued_by']}'),
              // Shareable achievement card data comes from a['share_card'].
              trailing: IconButton(icon: const Icon(Icons.share),
                  onPressed: () => showMsg(context,
                      'Share card: ${a['share_card']['title']} — ${a['share_card']['subtitle']}')),
            ))),
        const SizedBox(height: 16),
        Text('Progress to next tier', style: Theme.of(context).textTheme.titleMedium),
        ...progress.map((p) => Card(child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${medal[p['tier']]} ${p['rule']}: ${p['current']}/${p['threshold']} ${p['metric']}'),
                const SizedBox(height: 8),
                LinearProgressIndicator(value: (p['percent'] as num) / 100),
              ])))),
      ]);
    });
  }
}

class ProfileTab extends StatelessWidget {
  const ProfileTab({super.key});
  @override
  Widget build(BuildContext context) {
    return AsyncView(future: Future.wait([api.me(), api.notifications()]), builder: (results) {
      final me = results[0] as Map<String, dynamic>;
      final notes = ((results[1] as Map)['items'] as List).cast<Map<String, dynamic>>();
      return ListView(padding: const EdgeInsets.all(16), children: [
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
          crossAxisAlignment: CrossAxisAlignment.start, children: [
            const CircleAvatar(radius: 32, child: Icon(Icons.person, size: 32)),
            const SizedBox(height: 12),
            Text('${me['full_name']}', style: Theme.of(context).textTheme.titleLarge),
            Text('${me['designation']} · ${me['department']}'),
            Text('${me['email']}'),
            if (me['manager_name'] != null) Text('Reports to: ${me['manager_name']}'),
            if (me['company_name'] != null) Text('Company: ${me['company_name']}'),
            Text('Role: ${me['role']}'),
          ]))),
        const SizedBox(height: 8),
        Text('Notifications', style: Theme.of(context).textTheme.titleMedium),
        if (notes.isEmpty) const Text('No notifications.'),
        ...notes.map((n) => Card(child: ListTile(
              leading: Icon(n['is_read'] == true ? Icons.notifications_none : Icons.notifications_active,
                  color: n['is_read'] == true ? Colors.grey : Colors.teal),
              title: Text('${n['title']}'), subtitle: Text('${n['body']}')))),
        const SizedBox(height: 16),
        OutlinedButton.icon(
          icon: const Icon(Icons.logout), label: const Text('Secure logout'),
          onPressed: () async {
            await api.logout();
            if (!context.mounted) return;
            Navigator.of(context).pushReplacement(
                MaterialPageRoute(builder: (_) => const LoginScreen()));
          }),
      ]);
    });
  }
}
