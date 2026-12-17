import 'package:flutter/material.dart';
import '../main.dart';

/// Wellness dashboard: progress rings, meals, challenges, leaderboard,
/// manual log form. Auto vs manual data source is always labelled.
class WellnessScreen extends StatefulWidget {
  const WellnessScreen({super.key});
  @override
  State<WellnessScreen> createState() => _WellnessScreenState();
}

class _WellnessScreenState extends State<WellnessScreen> {
  late Future<dynamic> _future = _load();
  Future<dynamic> _load() => Future.wait(
      [api.wellnessDashboard(), api.challenges(), api.leaderboard()]);
  void _reload() => setState(() => _future = _load());

  final _steps = TextEditingController(text: '6000');
  final _sleep = TextEditingController(text: '7');
  final _water = TextEditingController(text: '2500');
  final _workout = TextEditingController(text: '100');
  bool _breakfast = true, _lunch = true, _dinner = false;
  String _source = 'manual';

  Future<void> _saveLog() async {
    try {
      final r = await api.logWellness({
        'steps': int.tryParse(_steps.text) ?? 0,
        'sleep_hours': double.tryParse(_sleep.text) ?? 0,
        'water_ml': int.tryParse(_water.text) ?? 0,
        'workout_kcal': double.tryParse(_workout.text) ?? 0,
        'breakfast': _breakfast, 'lunch': _lunch, 'dinner': _dinner,
        'source': _source,
      });
      if (!mounted) return;
      final issued = (r['awards_auto_issued'] as List);
      showMsg(context, 'Wellness score ${r['wellness_score']}'
          '${issued.isNotEmpty ? ' · 🏆 award earned!' : ''}');
      _reload();
    } catch (e) {
      if (mounted) showMsg(context, '$e');
    }
  }

  Widget _ring(String label, Map<String, dynamic> ring, String unit) {
    final percent = (ring['percent'] as num?)?.toDouble() ?? 0;
    return Column(children: [
      Stack(alignment: Alignment.center, children: [
        SizedBox(width: 92, height: 92, child: CircularProgressIndicator(
          value: percent / 100, strokeWidth: 9,
          backgroundColor: const Color(0xFFCCFBF1),
          valueColor: const AlwaysStoppedAnimation(Color(0xFF0D9488)))),
        Column(mainAxisSize: MainAxisSize.min, children: [
          Text('${ring['value']}$unit', style: const TextStyle(fontWeight: FontWeight.bold)),
          Text('${percent.toStringAsFixed(0)}%', style: const TextStyle(fontSize: 11)),
        ]),
      ]),
      const SizedBox(height: 6),
      Text('$label${ring['target'] != null ? ' / ${ring['target']}' : ''}',
          style: const TextStyle(fontSize: 12)),
      if (ring['source'] != null)
        Text(ring['source'] == 'auto' ? '⌚ auto-measured' : '✍️ manual',
            style: const TextStyle(fontSize: 10, color: Colors.grey)),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: AsyncView(future: _future, builder: (results) {
        final dash = results[0] as Map<String, dynamic>;
        final rings = dash['rings'] as Map<String, dynamic>;
        final meals = dash['meals'] as Map<String, dynamic>;
        final challenges = ((results[1] as Map)['items'] as List).cast<Map<String, dynamic>>();
        final board = ((results[2] as Map)['items'] as List).cast<Map<String, dynamic>>();
        return ListView(padding: const EdgeInsets.all(16), children: [
          Text('Wellness score: ${dash['wellness_score']}/100',
              style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 16),
          Wrap(spacing: 18, runSpacing: 18, alignment: WrapAlignment.spaceAround, children: [
            _ring('Steps', rings['steps'], ''),
            _ring('Sleep', rings['sleep_hours'], 'h'),
            _ring('Water', rings['water_ml'], 'ml'),
            _ring('Workout', rings['workout_kcal'], ' kcal'),
          ]),
          const SizedBox(height: 16),
          Card(child: ListTile(
            leading: const Icon(Icons.restaurant),
            title: Text('Meals: breakfast ${meals['breakfast'] == true ? '✅' : '⬜'} · '
                'lunch ${meals['lunch'] == true ? '✅' : '⬜'} · '
                'dinner ${meals['dinner'] == true ? '✅' : '⬜'}'),
            subtitle: Text(meals['reminder_window'] != null
                ? 'Reminders: ${meals['reminder_window']}' : ''),
          )),
          Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
            crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Log today', style: TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 10),
              Row(children: [
                Expanded(child: TextField(controller: _steps, keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Steps'))),
                const SizedBox(width: 10),
                Expanded(child: TextField(controller: _sleep, keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Sleep (h)'))),
              ]),
              Row(children: [
                Expanded(child: TextField(controller: _water, keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Water (ml)'))),
                const SizedBox(width: 10),
                Expanded(child: TextField(controller: _workout, keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Workout (kcal)'))),
              ]),
              Wrap(children: [
                for (final (label, value, setter) in <(String, bool, ValueChanged<bool>)>[
                  ('Breakfast', _breakfast, (v) => setState(() => _breakfast = v)),
                  ('Lunch', _lunch, (v) => setState(() => _lunch = v)),
                  ('Dinner', _dinner, (v) => setState(() => _dinner = v)),
                ])
                  Row(mainAxisSize: MainAxisSize.min, children: [
                    Checkbox(value: value, onChanged: (v) => setter(v ?? false)),
                    Text(label),
                  ]),
              ]),
              DropdownButtonFormField<String>(
                value: _source,
                decoration: const InputDecoration(labelText: 'Data source'),
                items: const [
                  DropdownMenuItem(value: 'manual', child: Text('✍️ Manual entry')),
                  DropdownMenuItem(value: 'auto', child: Text('⌚ Automatic (wearable / health app)')),
                ],
                onChanged: (v) => setState(() => _source = v ?? 'manual'),
              ),
              const SizedBox(height: 12),
              FilledButton(onPressed: _saveLog, child: const Text('Save wellness log')),
            ]))),
          const SizedBox(height: 8),
          Text('Challenges', style: Theme.of(context).textTheme.titleMedium),
          ...challenges.map((ch) => Card(child: ListTile(
                leading: const Icon(Icons.flag, color: Colors.teal),
                title: Text('${ch['title']}'),
                subtitle: Text('${ch['metric']} target ${ch['target']} · ${ch['duration_days']} days · '
                    '${ch['participants']} participants'
                    '${ch['joined'] == true ? ' · my progress ${ch['my_progress']}' : ''}'),
                trailing: ch['joined'] == true
                    ? const Icon(Icons.check_circle, color: Colors.teal)
                    : FilledButton(onPressed: () async {
                        try { await api.joinChallenge(ch['id'] as int); _reload(); }
                        catch (e) { if (mounted) showMsg(context, '$e'); }
                      }, child: const Text('Join')),
              ))),
          const SizedBox(height: 8),
          Text('Leaderboard', style: Theme.of(context).textTheme.titleMedium),
          ...board.map((r) => Card(child: ListTile(
                leading: Text('#${r['rank']}', style: const TextStyle(fontWeight: FontWeight.bold)),
                title: Text('${r['full_name']}'),
                subtitle: Text('${r['department']}'),
                trailing: Text('${r['points']} pts'),
              ))),
          const SizedBox(height: 8),
          Text('History (7 days)', style: Theme.of(context).textTheme.titleMedium),
          ...((dash['history'] as List).cast<Map<String, dynamic>>()).map((h) =>
              ListTile(dense: true,
                  title: Text('${h['date']} · score ${h['score']} · ${h['steps']} steps'),
                  trailing: Text(h['source'] == 'auto' ? '⌚ auto' : '✍️ manual'))),
        ]);
      }),
    );
  }
}
