import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../main.dart';

/// Leave + permission requests: apply, track status, cancel.
class RequestsScreen extends StatefulWidget {
  const RequestsScreen({super.key});
  @override
  State<RequestsScreen> createState() => _RequestsScreenState();
}

class _RequestsScreenState extends State<RequestsScreen> {
  late Future<dynamic> _future = _load();
  Future<dynamic> _load() =>
      Future.wait([api.myLeave(), api.myPermissions(), api.leaveBalances()]);
  void _reload() => setState(() => _future = _load());
  final _fmt = DateFormat('yyyy-MM-dd');

  Future<DateTime?> _pickDate() => showDatePicker(
        context: context,
        initialDate: DateTime.now().add(const Duration(days: 1)),
        firstDate: DateTime.now().subtract(const Duration(days: 30)),
        lastDate: DateTime.now().add(const Duration(days: 365)),
      );

  Future<void> _applyLeave() async {
    String type = 'casual';
    DateTime? start, end;
    final reason = TextEditingController();
    final ok = await showDialog<bool>(context: context, builder: (ctx) =>
      StatefulBuilder(builder: (ctx, setLocal) => AlertDialog(
        title: const Text('Apply for leave'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          DropdownButtonFormField<String>(
            value: type,
            items: const ['casual', 'sick', 'earned']
                .map((t) => DropdownMenuItem(value: t, child: Text(t))).toList(),
            onChanged: (v) => setLocal(() => type = v ?? 'casual'),
            decoration: const InputDecoration(labelText: 'Leave type')),
          ListTile(title: Text('Start: ${start == null ? 'pick' : _fmt.format(start!)}'),
              trailing: const Icon(Icons.calendar_month),
              onTap: () async { final d = await _pickDate(); if (d != null) setLocal(() => start = d); }),
          ListTile(title: Text('End: ${end == null ? 'pick' : _fmt.format(end!)}'),
              trailing: const Icon(Icons.calendar_month),
              onTap: () async { final d = await _pickDate(); if (d != null) setLocal(() => end = d); }),
          TextField(controller: reason, decoration: const InputDecoration(labelText: 'Reason')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Apply')),
        ],
      )));
    if (ok != true || start == null || end == null) return;
    try {
      await api.applyLeave({'leave_type': type, 'start_date': _fmt.format(start!),
          'end_date': _fmt.format(end!), 'reason': reason.text});
      if (mounted) showMsg(context, 'Leave applied');
    } catch (e) { if (mounted) showMsg(context, '$e'); }
    _reload();
  }

  Future<void> _applyPermission() async {
    String kind = 'late_arrival';
    DateTime? day;
    final reason = TextEditingController();
    final ok = await showDialog<bool>(context: context, builder: (ctx) =>
      StatefulBuilder(builder: (ctx, setLocal) => AlertDialog(
        title: const Text('Permission request'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          DropdownButtonFormField<String>(
            value: kind,
            items: const [
              DropdownMenuItem(value: 'late_arrival', child: Text('Late arrival')),
              DropdownMenuItem(value: 'early_departure', child: Text('Early departure')),
              DropdownMenuItem(value: 'short_absence', child: Text('Short absence')),
            ],
            onChanged: (v) => setLocal(() => kind = v ?? 'late_arrival'),
            decoration: const InputDecoration(labelText: 'Kind')),
          ListTile(title: Text('Date: ${day == null ? 'pick' : _fmt.format(day!)}'),
              trailing: const Icon(Icons.calendar_month),
              onTap: () async { final d = await _pickDate(); if (d != null) setLocal(() => day = d); }),
          TextField(controller: reason, decoration: const InputDecoration(labelText: 'Reason')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Request')),
        ],
      )));
    if (ok != true || day == null) return;
    try {
      await api.applyPermission({'kind': kind, 'req_date': _fmt.format(day!),
          'start_time': '09:00', 'end_time': '10:30', 'reason': reason.text});
      if (mounted) showMsg(context, 'Permission requested');
    } catch (e) { if (mounted) showMsg(context, '$e'); }
    _reload();
  }

  Color _statusColor(String s) => switch (s) {
        'approved' => Colors.green, 'rejected' => Colors.red,
        'cancelled' => Colors.grey, _ => Colors.orange,
      };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: RefreshIndicator(
        onRefresh: () async => _reload(),
        child: AsyncView(future: _future, builder: (results) {
          final leave = ((results[0] as Map)['items'] as List).cast<Map<String, dynamic>>();
          final perms = ((results[1] as Map)['items'] as List).cast<Map<String, dynamic>>();
          final balances = ((results[2] as Map)['balances'] as List).cast<Map<String, dynamic>>();
          return ListView(padding: const EdgeInsets.all(16), children: [
            Wrap(spacing: 8, children: balances.map((b) => Chip(
                label: Text('${b['leave_type']}: ${b['available']}/${b['annual_days']}'))).toList()),
            const SizedBox(height: 16),
            Text('Leave requests', style: Theme.of(context).textTheme.titleMedium),
            if (leave.isEmpty) const Text('No leave requests yet.'),
            ...leave.map((r) => Card(child: ListTile(
                  title: Text('${r['leave_type']} · ${r['start_date']} → ${r['end_date']} (${r['days']}d)'),
                  subtitle: Text('${r['reason']}'),
                  trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                    Chip(label: Text('${r['status']}'),
                        backgroundColor: _statusColor('${r['status']}').withValues(alpha: .15)),
                    if (r['status'] == 'pending')
                      IconButton(icon: const Icon(Icons.cancel), tooltip: 'Cancel',
                          onPressed: () async {
                            try { await api.cancelLeave(r['id'] as int); } catch (e) {
                              if (mounted) showMsg(context, '$e');
                            }
                            _reload();
                          }),
                  ]),
                ))),
            const SizedBox(height: 16),
            Text('Permission requests', style: Theme.of(context).textTheme.titleMedium),
            if (perms.isEmpty) const Text('No permission requests yet.'),
            ...perms.map((r) => Card(child: ListTile(
                  title: Text('${r['kind']} · ${r['req_date']} ${r['start_time']}–${r['end_time']}'),
                  subtitle: Text('${r['reason']}'),
                  trailing: Chip(label: Text('${r['status']}'),
                      backgroundColor: _statusColor('${r['status']}').withValues(alpha: .15)),
                ))),
          ]);
        }),
      ),
      floatingActionButton: Column(mainAxisSize: MainAxisSize.min, children: [
        FloatingActionButton.extended(
            heroTag: 'perm', onPressed: _applyPermission,
            icon: const Icon(Icons.timer), label: const Text('Permission')),
        const SizedBox(height: 10),
        FloatingActionButton.extended(
            heroTag: 'leave', onPressed: _applyLeave,
            icon: const Icon(Icons.event_note), label: const Text('Apply leave')),
      ]),
    );
  }
}
