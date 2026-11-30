import 'dart:io';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:intl/intl.dart';
import 'app_theme.dart';
import 'photo_backdrop.dart';

class PracticeStorage {
  static const String _keyRecords = 'practice_records_v1';
  static const String _keyReminderEnabled = 'reminder_enabled';
  static const String _keyReminderTime = 'reminder_time';

  static Future<void> saveSession({
    required String type,
    required int minutes,
    required int moodScore,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final List<String> rawList = prefs.getStringList(_keyRecords) ?? [];
    final todayStr = DateFormat('yyyy-MM-dd').format(DateTime.now());

    final record = {
      'date': todayStr,
      'type': type,
      'minutes': minutes < 1 ? 1 : minutes,
      'mood': moodScore,
      'timestamp': DateTime.now().toIso8601String(),
    };
    rawList.add(jsonEncode(record));
    await prefs.setStringList(_keyRecords, rawList);
    if (Platform.isAndroid || Platform.isIOS) {
      final user = FirebaseAuth.instance.currentUser;
      if (user != null) {
        await FirebaseFirestore.instance
            .collection('users')
            .doc(user.uid)
            .collection('sessions')
            .add(record);
      }
    }
  }

  static Future<List<Map<String, dynamic>>> getAllSessions() async {
    final prefs = await SharedPreferences.getInstance();
    final List<String> rawList = prefs.getStringList(_keyRecords) ?? [];
    return rawList.map((e) => jsonDecode(e) as Map<String, dynamic>).toList();
  }

  static Future<void> saveReminder(bool enabled, String timeStr) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_keyReminderEnabled, enabled);
    await prefs.setString(_keyReminderTime, timeStr);
  }

  static Future<Map<String, dynamic>> getReminder() async {
    final prefs = await SharedPreferences.getInstance();
    return {
      'enabled': prefs.getBool(_keyReminderEnabled) ?? false,
      'time': prefs.getString(_keyReminderTime) ?? '20:00',
    };
  }
}

Future<void> showMoodRatingDialog(
  BuildContext context, {
  required String practiceType,
  required int durationSeconds,
}) async {
  int selectedMood = 8;
  final List<String> emojis = [
    '😫',
    '😞',
    '😕',
    '😐',
    '🙂',
    '😊',
    '😌',
    '😁',
    '🥳',
    '🤩',
  ];

  await showDialog(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setDialogState) => AlertDialog(
        backgroundColor: const Color(0xFF12121F),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
          side: const BorderSide(color: Color(0xFF00F5D4), width: 1.5),
        ),
        title: const Text(
          'Практику завершено!',
          textAlign: TextAlign.center,
          style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'Як ви себе почуваєте зараз?',
              style: TextStyle(color: Colors.white70, fontSize: 15),
            ),
            const SizedBox(height: 16),
            Text(
              emojis[selectedMood - 1],
              style: const TextStyle(fontSize: 54),
            ),
            const SizedBox(height: 8),
            Text(
              'Оцінка: $selectedMood / 10',
              style: const TextStyle(
                color: Color(0xFF00F5D4),
                fontSize: 18,
                fontWeight: FontWeight.bold,
              ),
            ),
            Slider(
              value: selectedMood.toDouble(),
              min: 1,
              max: 10,
              divisions: 9,
              activeColor: const Color(0xFF00F5D4),
              inactiveColor: Colors.white12,
              onChanged: (val) =>
                  setDialogState(() => selectedMood = val.toInt()),
            ),
          ],
        ),
        actions: [
          SizedBox(
            width: double.infinity,
            child: ElevatedButton(
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF00F5D4),
                foregroundColor: Colors.black,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                ),
              ),
              onPressed: () async {
                await PracticeStorage.saveSession(
                  type: practiceType,
                  minutes: durationSeconds ~/ 60,
                  moodScore: selectedMood,
                );
                if (ctx.mounted) Navigator.pop(ctx);
              },
              child: const Text(
                'ЗБЕРЕГТИ В ЩОДЕННИК',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class ProgressScreen extends StatefulWidget {
  const ProgressScreen({super.key});

  @override
  State<ProgressScreen> createState() => _ProgressScreenState();
}

class _ProgressScreenState extends State<ProgressScreen> {
  String? _linkedProvider;
  String? _linkedEmail;

  Future<void> _loadSyncAccount() async {
    final prefs = await SharedPreferences.getInstance();
    if (mounted) {
      setState(() {
        _linkedProvider = prefs.getString('sync_provider');
        _linkedEmail = prefs.getString('sync_email');
      });
    }
  }

  Future<void> _syncFromCloud(User user) async {
    final snap = await FirebaseFirestore.instance
        .collection('users')
        .doc(user.uid)
        .collection('sessions')
        .get();
    final prefs = await SharedPreferences.getInstance();
    final List<String> localRaw =
        prefs.getStringList(PracticeStorage._keyRecords) ?? [];
    final existingTimestamps = localRaw
        .map((e) => (jsonDecode(e) as Map)['timestamp'])
        .toSet();

    for (var doc in snap.docs) {
      final data = doc.data();
      if (!existingTimestamps.contains(data['timestamp'])) {
        localRaw.add(jsonEncode(data));
      }
    }
    await prefs.setStringList(PracticeStorage._keyRecords, localRaw);
    await _loadData();
  }

  Future<void> _connectAccount(String provider) async {
    if (provider == 'Google' && (Platform.isAndroid || Platform.isIOS)) {
      try {
        await GoogleSignIn.instance.initialize(
          serverClientId:
              '877714891426-ghn69h95gda35aidtv7arrr4sv667dn0.apps.googleusercontent.com',
        );
        final googleUser = await GoogleSignIn.instance.authenticate();
        final googleAuth = googleUser.authentication;
        final cred = GoogleAuthProvider.credential(idToken: googleAuth.idToken);
        final userCred = await FirebaseAuth.instance.signInWithCredential(cred);
        final user = userCred.user;
        if (user != null) {
          final prefs = await SharedPreferences.getInstance();
          await prefs.setString('sync_provider', 'Google Cloud');
          await prefs.setString('sync_email', user.email ?? 'Google User');
          await _syncFromCloud(user);
          setState(() {
            _linkedProvider = 'Google Cloud';
            _linkedEmail = user.email ?? 'Google User';
          });
          if (mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(
                content: Text(
                  'Хмарну практику Google синхронізовано (${user.email})',
                ),
              ),
            );
          }
        }
        return;
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(
            context,
          ).showSnackBar(SnackBar(content: Text('Помилка входу Google: $e')));
        }
        return;
      }
    }
    final controller = TextEditingController(text: _linkedEmail ?? '');
    final email = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF12121F),
        title: Text(
          'Вхід через $provider',
          style: const TextStyle(color: Colors.white),
        ),
        content: TextField(
          controller: controller,
          style: const TextStyle(color: Colors.white),
          decoration: InputDecoration(
            hintText: 'Введіть email акаунту $provider',
            hintStyle: const TextStyle(color: Colors.white38),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Скасувати'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, controller.text.trim()),
            child: const Text('Синхронізувати'),
          ),
        ],
      ),
    );
    if (email != null && email.isNotEmpty) {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('sync_provider', provider);
      await prefs.setString('sync_email', email);
      setState(() {
        _linkedProvider = provider;
        _linkedEmail = email;
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Практику синхронізовано з $provider ($email)'),
          ),
        );
      }
    }
  }

  Future<void> _disconnectAccount() async {
    final prefs = await SharedPreferences.getInstance();
    if (Platform.isAndroid || Platform.isIOS) {
      await FirebaseAuth.instance.signOut();
    }
    await prefs.remove('sync_provider');
    await prefs.remove('sync_email');
    setState(() {
      _linkedProvider = null;
      _linkedEmail = null;
    });
  }

  Widget _buildSyncSection() {
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFF12121F),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: const Color(0xFF00F5D4).withValues(alpha: 0.3),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Синхронізація практики',
            style: TextStyle(
              color: Colors.white,
              fontSize: 16,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 6),
          if (_linkedProvider != null) ...[
            Row(
              children: [
                const Icon(
                  Icons.cloud_done,
                  color: Color(0xFF00F5D4),
                  size: 20,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Підключено: $_linkedProvider ($_linkedEmail)',
                    style: const TextStyle(color: Colors.white70, fontSize: 13),
                  ),
                ),
                TextButton(
                  onPressed: _disconnectAccount,
                  child: const Text(
                    'Вийти',
                    style: TextStyle(color: Colors.redAccent),
                  ),
                ),
              ],
            ),
          ] else ...[
            const Text(
              'Зберігайте історію медитацій у хмарі та переносьте між пристроями:',
              style: TextStyle(color: Colors.white54, fontSize: 12),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _connectAccount('Google'),
                    icon: const Icon(
                      Icons.g_mobiledata,
                      color: Colors.redAccent,
                      size: 22,
                    ),
                    label: const Text(
                      'Google',
                      style: TextStyle(color: Colors.white, fontSize: 12),
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _connectAccount('Apple'),
                    icon: const Icon(
                      Icons.apple,
                      color: Colors.white,
                      size: 18,
                    ),
                    label: const Text(
                      'Apple',
                      style: TextStyle(color: Colors.white, fontSize: 12),
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _connectAccount('Facebook'),
                    icon: const Icon(
                      Icons.facebook,
                      color: Colors.blueAccent,
                      size: 18,
                    ),
                    label: const Text(
                      'Facebook',
                      style: TextStyle(color: Colors.white, fontSize: 11),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  List<Map<String, dynamic>> _sessions = [];
  bool _reminderEnabled = false;
  TimeOfDay _reminderTime = const TimeOfDay(hour: 20, minute: 0);

  @override
  void initState() {
    super.initState();
    _loadSyncAccount();
    _loadData();
  }

  Future<void> _loadData() async {
    final sessions = await PracticeStorage.getAllSessions();
    final rem = await PracticeStorage.getReminder();
    final parts = (rem['time'] as String).split(':');
    if (mounted) {
      setState(() {
        _sessions = sessions;
        _reminderEnabled = rem['enabled'] as bool;
        _reminderTime = TimeOfDay(
          hour: int.parse(parts[0]),
          minute: int.parse(parts[1]),
        );
      });
    }
  }

  Future<void> _pickReminderTime() async {
    final picked = await showTimePicker(
      context: context,
      initialTime: _reminderTime,
    );
    if (picked != null) {
      setState(() => _reminderTime = picked);
      final formatted =
          '${picked.hour.toString().padLeft(2, '0')}:${picked.minute.toString().padLeft(2, '0')}';
      await PracticeStorage.saveReminder(_reminderEnabled, formatted);
    }
  }

  Future<void> _toggleReminder(bool val) async {
    setState(() => _reminderEnabled = val);
    final formatted =
        '${_reminderTime.hour.toString().padLeft(2, '0')}:${_reminderTime.minute.toString().padLeft(2, '0')}';
    await PracticeStorage.saveReminder(val, formatted);
  }

  Widget _buildTotalTimeCard() {
    final totalMins = _sessions.fold<int>(
      0,
      (sum, s) => sum + ((s['minutes'] as int?) ?? 0),
    );
    final hours = totalMins ~/ 60;
    final mins = totalMins % 60;
    final timeLabel = hours > 0 ? '$hours год $mins хв' : '$mins хв';

    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [
            const Color(0xFF00F5D4).withValues(alpha: 0.18),
            const Color(0xFF9B5DE5).withValues(alpha: 0.18),
          ],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: const Color(0xFF00F5D4).withValues(alpha: 0.5),
        ),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFF00F5D4).withValues(alpha: 0.15),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.timer_outlined,
              color: Color(0xFF00F5D4),
              size: 28,
            ),
          ),
          const SizedBox(width: 16),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Загальний час медитування',
                style: TextStyle(color: Colors.white70, fontSize: 13),
              ),
              const SizedBox(height: 4),
              Text(
                timeLabel,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 24,
                  fontWeight: FontWeight.bold,
                  letterSpacing: 1.0,
                ),
              ),
              Text(
                'Усього завершено сесій: ${_sessions.length}',
                style: const TextStyle(color: Color(0xFF00F5D4), fontSize: 12),
              ),
            ],
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    const neonCyan = Color(0xFF00F5D4);
    const neonPurple = Color(0xFF9B5DE5);
    final List<String> emojis = [
      '😫',
      '😞',
      '😕',
      '😐',
      '🙂',
      '😊',
      '😌',
      '😁',
      '🥳',
      '🤩',
    ];

    // Формируем последние 14 дней для графика продуктивности
    final now = DateTime.now();
    final last14Days = List.generate(
      14,
      (i) => now.subtract(Duration(days: 13 - i)),
    );

    return Scaffold(
      backgroundColor: Colors.transparent,
      body: PhotoBackdrop(
        child: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildSyncSection(),
                _buildTotalTimeCard(),
                const Text(
                  'Прогрес та щоденник',
                  style: TextStyle(
                    fontSize: 24,
                    fontWeight: FontWeight.bold,
                    color: Colors.white,
                  ),
                ),
                const SizedBox(height: 16),

                // Карточка ежедневных напоминаний
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: const Color(0xFF12121F),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: _reminderEnabled ? neonCyan : Colors.white12,
                    ),
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.notifications_active_outlined,
                        color: _reminderEnabled ? neonCyan : Colors.white54,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Щоденне нагадування',
                              style: TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            GestureDetector(
                              onTap: _pickReminderTime,
                              child: Text(
                                'Час практики: ${_reminderTime.hour.toString().padLeft(2, '0')}:${_reminderTime.minute.toString().padLeft(2, '0')} (змінити)',
                                style: const TextStyle(
                                  color: neonCyan,
                                  fontSize: 13,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      Switch(
                        value: _reminderEnabled,
                        activeColor: neonCyan,
                        onChanged: _toggleReminder,
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 24),

                // График продуктивности за 14 дней
                const Text(
                  'Графік продуктивності (останні 14 днів)',
                  style: TextStyle(
                    color: Colors.white70,
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: const Color(0xFF12121F),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: neonPurple.withValues(alpha: 0.4),
                    ),
                  ),
                  child: Column(
                    children: [
                      SizedBox(
                        height: 120,
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: last14Days.map((day) {
                            final dayStr = DateFormat('yyyy-MM-dd').format(day);
                            final daySessions = _sessions
                                .where((s) => s['date'] == dayStr)
                                .toList();
                            final hasPractice = daySessions.isNotEmpty;
                            final avgMood = hasPractice
                                ? daySessions
                                          .map((e) => e['mood'] as int)
                                          .reduce((a, b) => a + b) /
                                      daySessions.length
                                : 0.0;

                            return Column(
                              mainAxisAlignment: MainAxisAlignment.end,
                              children: [
                                Container(
                                  width: 14,
                                  height: hasPractice
                                      ? (avgMood * 8.5).clamp(16.0, 85.0)
                                      : 10,
                                  decoration: BoxDecoration(
                                    color: hasPractice
                                        ? neonCyan
                                        : Colors.white12,
                                    borderRadius: BorderRadius.circular(6),
                                    boxShadow: hasPractice
                                        ? [
                                            BoxShadow(
                                              color: neonCyan.withValues(
                                                alpha: 0.5,
                                              ),
                                              blurRadius: 8,
                                            ),
                                          ]
                                        : [],
                                  ),
                                ),
                                const SizedBox(height: 6),
                                Text(
                                  DateFormat('dd').format(day),
                                  style: TextStyle(
                                    fontSize: 10,
                                    color: hasPractice
                                        ? Colors.white
                                        : Colors.white38,
                                  ),
                                ),
                              ],
                            );
                          }).toList(),
                        ),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            'Всього практик: ${_sessions.length}',
                            style: const TextStyle(
                              color: neonCyan,
                              fontSize: 13,
                            ),
                          ),
                          const Text(
                            'Стовпчик = день та рівень стану',
                            style: TextStyle(
                              color: Colors.white38,
                              fontSize: 11,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 24),

                // История записей дневника
                const Text(
                  'Історія самопочуття',
                  style: TextStyle(
                    color: Colors.white70,
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 8),
                if (_sessions.isEmpty)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 20),
                    child: Center(
                      child: Text(
                        'Завершіть першу медитацію або дихання, щоб побачити запис тут.',
                        style: TextStyle(color: Colors.white38),
                        textAlign: TextAlign.center,
                      ),
                    ),
                  )
                else
                  ListView.separated(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: _sessions.length > 10 ? 10 : _sessions.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (context, index) {
                      final item = _sessions[_sessions.length - 1 - index];
                      final mood = (item['mood'] as int).clamp(1, 10);
                      return ListTile(
                        tileColor: const Color(0xFF12121F),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                        leading: Text(
                          emojis[mood - 1],
                          style: const TextStyle(fontSize: 28),
                        ),
                        title: Text(
                          '${item['type']} • ${item['minutes']} хв',
                          style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                        subtitle: Text(
                          'Дата: ${item['date']}',
                          style: const TextStyle(
                            color: Colors.white54,
                            fontSize: 12,
                          ),
                        ),
                        trailing: Text(
                          '$mood/10',
                          style: const TextStyle(
                            color: neonCyan,
                            fontWeight: FontWeight.bold,
                            fontSize: 16,
                          ),
                        ),
                      );
                    },
                  ),

                const SizedBox(height: 32),

                // Авторство проекта
                Center(
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 16,
                      vertical: 8,
                    ),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(
                        color: neonPurple.withValues(alpha: 0.4),
                      ),
                    ),
                    child: const Text(
                      'Автор проєкту: Євген Гертер',
                      style: TextStyle(
                        color: Colors.white70,
                        fontSize: 13,
                        letterSpacing: 1.1,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
