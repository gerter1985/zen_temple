import 'dart:async';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import 'progress_screen.dart';
import 'app_theme.dart';
import 'photo_backdrop.dart';

class BreathingScreen extends StatefulWidget {
  const BreathingScreen({super.key});

  @override
  State<BreathingScreen> createState() => _BreathingScreenState();
}

class _BreathingScreenState extends State<BreathingScreen> {
  final List<Map<String, dynamic>> _techniques = [
    {
      'name': 'Квадрат (4-4-4-4)',
      'inhale': 4,
      'hold1': 4,
      'exhale': 4,
      'hold2': 4,
      'color': const Color(0xFF00F5D4),
    },
    {
      'name': 'Релакс (4-7-8)',
      'inhale': 4,
      'hold1': 7,
      'exhale': 8,
      'hold2': 0,
      'color': const Color(0xFF9B5DE5),
    },
    {
      'name': 'Рівний подих (5-5)',
      'inhale': 5,
      'hold1': 0,
      'exhale': 5,
      'hold2': 0,
      'color': const Color(0xFF00BBF9),
    },
    {
      'name': 'Баланс (4-2-6-2)',
      'inhale': 4,
      'hold1': 2,
      'exhale': 6,
      'hold2': 2,
      'color': const Color(0xFFF15BB5),
    },
  ];

  final List<Map<String, String>> _musicTracks = [
    {'name': 'Без музики (тиша)', 'file': ''},
    {'name': '1. ambient_home.mp3', 'file': 'audio/music/ambient_home.mp3'},
    {'name': '2. Релакс', 'file': 'audio/music/track_10.mp3'},
    {'name': '3. Космос', 'file': 'audio/music/track_11.mp3'},
    {'name': '4. Планети', 'file': 'audio/music/track_12.mp3'},
    {'name': '5. Ріка', 'file': 'audio/music/track_13.mp3'},
    {'name': '6. Дощ', 'file': 'audio/music/track_2.mp3'},
    {'name': '7. Природа', 'file': 'audio/music/track_3.mp3'},
    {'name': '8. Будда', 'file': 'audio/music/track_4.mp3'},
    {'name': '9. В глибині', 'file': 'audio/music/track_5.mp3'},
    {'name': '10. Дощ природа', 'file': 'audio/music/track_6.mp3'},
    {'name': '11. Флейта', 'file': 'audio/music/track_7.mp3'},
    {'name': '12. Співоча чаша', 'file': 'audio/music/track_8.mp3'},
    {'name': '13. Повне погруження', 'file': 'audio/music/track_9.mp3'},
  ];

  final List<Map<String, String>> _signals = [
    {'id': 'gong', 'name': 'Гонг', 'file': 'audio/bells/gong.mp3'},
    {'id': 'bowl_1', 'name': 'Чаша 1', 'file': 'audio/bells/bowl_1.mp3'},
    {'id': 'bowl_2', 'name': 'Чаша 2', 'file': 'audio/bells/bowl_2.mp3'},
    {'id': 'bell_1', 'name': 'Дзвін 1', 'file': 'audio/bells/bell_1.mp3'},
    {'id': 'bell_2', 'name': 'Дзвін 2', 'file': 'audio/bells/bell_2.mp3'},
  ];

  int _selectedTechIndex = 0;
  int _selectedTrackIndex = 1;
  int _selectedDurationMinutes = 5;
  String _selectedSignalId = 'gong';
  bool _signalAtEnd = true;
  final List<int> _customSignalMinutes = <int>[];

  bool _isRunning = false;
  int _elapsedSeconds = 0;
  Timer? _mainTimer;

  String _phaseText = 'ГОТОВІ';
  int _phaseSecondsLeft = 0;
  double _circleScale = 0.55;
  int _phaseDurationMs = 500;

  final AudioPlayer _musicPlayer = AudioPlayer();
  final AudioPlayer _bellPlayer = AudioPlayer();

  @override
  void dispose() {
    _mainTimer?.cancel();
    _musicPlayer.dispose();
    _bellPlayer.dispose();
    super.dispose();
  }

  Future<void> _playSignal() async {
    final signal = _signals.firstWhere((s) => s['id'] == _selectedSignalId);
    try {
      await _bellPlayer.stop();
      await _bellPlayer.play(AssetSource(signal['file']!));
    } catch (e) {
      debugPrint('Помилка сигналу: ${signal['file']}');
    }
  }

  Future<void> _startBreathing() async {
    setState(() {
      _isRunning = true;
      _elapsedSeconds = 0;
    });

    final musicFile = _musicTracks[_selectedTrackIndex]['file']!;
    if (musicFile.isNotEmpty) {
      try {
        await _musicPlayer.setReleaseMode(ReleaseMode.loop);
        await _musicPlayer.setVolume(0.5);
        await _musicPlayer.play(AssetSource(musicFile));
      } catch (e) {
        debugPrint('Трек не знайдено: $musicFile');
      }
    }

    _updateBreathCycle(0);

    _mainTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      setState(() => _elapsedSeconds++);

      if (_elapsedSeconds % 60 == 0) {
        final currentMinute = _elapsedSeconds ~/ 60;
        if (_customSignalMinutes.contains(currentMinute)) {
          _playSignal();
        }
        if (_selectedDurationMinutes > 0 &&
            currentMinute == _selectedDurationMinutes &&
            _signalAtEnd) {
          _playSignal();
        }
      }

      _updateBreathCycle(_elapsedSeconds);
    });
  }

  void _updateBreathCycle(int totalElapsed) {
    final tech = _techniques[_selectedTechIndex];
    final int inhale = tech['inhale'];
    final int hold1 = tech['hold1'];
    final int exhale = tech['exhale'];
    final int hold2 = tech['hold2'];
    final int cycleLength = inhale + hold1 + exhale + hold2;
    final int pos = totalElapsed % cycleLength;

    setState(() {
      if (pos < inhale) {
        _phaseText = 'ВДИХ';
        _phaseSecondsLeft = inhale - pos;
        if (pos == 0) {
          _phaseDurationMs = inhale * 1000;
          _circleScale = 1.0;
        }
      } else if (pos < inhale + hold1) {
        _phaseText = 'ЗАТРИМКА';
        _phaseSecondsLeft = (inhale + hold1) - pos;
        _phaseDurationMs = 200;
        _circleScale = 1.0;
      } else if (pos < inhale + hold1 + exhale) {
        _phaseText = 'ВИДИХ';
        _phaseSecondsLeft = (inhale + hold1 + exhale) - pos;
        if (pos == inhale + hold1) {
          _phaseDurationMs = exhale * 1000;
          _circleScale = 0.55;
        }
      } else {
        _phaseText = 'ЗАТРИМКА';
        _phaseSecondsLeft = cycleLength - pos;
        _phaseDurationMs = 200;
        _circleScale = 0.55;
      }
    });
  }

  Future<void> _stopBreathing() async {
    _mainTimer?.cancel();
    await _musicPlayer.stop();
    final sec = _elapsedSeconds;
    setState(() {
      _isRunning = false;
      _phaseText = 'ГОТОВІ';
      _phaseSecondsLeft = 0;
      _phaseDurationMs = 600;
      _circleScale = 0.55;
    });
    if (mounted) {
      await showMoodRatingDialog(
        context,
        practiceType: 'Дихання (${_techniques[_selectedTechIndex]['name']})',
        durationSeconds: sec,
      );
    }
  }

  String _formatTime(int totalSeconds) {
    final minutes = (totalSeconds ~/ 60).toString().padLeft(2, '0');
    final seconds = (totalSeconds % 60).toString().padLeft(2, '0');
    return '$minutes:$seconds';
  }

  void _addCustomMinuteDialog() {
    int tempMinute = 3;
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: appTheme.cardColor,
        title: const Text(
          'Сигнал на хвилині',
          style: TextStyle(color: Colors.white),
        ),
        content: StatefulBuilder(
          builder: (context, setDialogState) => Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'На $tempMinute-й хвилині',
                style: TextStyle(color: appTheme.primary, fontSize: 18),
              ),
              Slider(
                value: tempMinute.toDouble(),
                min: 1,
                max: 60,
                divisions: 59,
                activeColor: appTheme.primary,
                onChanged: (val) =>
                    setDialogState(() => tempMinute = val.toInt()),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text(
              'Скасувати',
              style: TextStyle(color: Colors.white54),
            ),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: appTheme.primary,
              foregroundColor: Colors.black,
            ),
            onPressed: () {
              if (!_customSignalMinutes.contains(tempMinute)) {
                setState(() {
                  _customSignalMinutes.add(tempMinute);
                  _customSignalMinutes.sort();
                });
              }
              Navigator.pop(context);
            },
            child: const Text('Додати'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final activeColor = _techniques[_selectedTechIndex]['color'] as Color;
    final durations = '5,10,15,0'.split(',').map(int.parse).toList();

    return Scaffold(
      backgroundColor: Colors.transparent,
      body: PhotoBackdrop(
        child: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Дихання',
                      style: TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.bold,
                        color: Colors.white,
                      ),
                    ),
                    Text(
                      _formatTime(_elapsedSeconds),
                      style: TextStyle(
                        fontSize: 20,
                        color: activeColor,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  decoration: BoxDecoration(
                    color: appTheme.cardColor,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: activeColor.withValues(alpha: 0.4),
                    ),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<int>(
                      value: _selectedTechIndex,
                      isExpanded: true,
                      dropdownColor: appTheme.cardColor,
                      icon: Icon(Icons.air, color: activeColor),
                      items: List.generate(
                        _techniques.length,
                        (index) => DropdownMenuItem(
                          value: index,
                          child: Text(
                            _techniques[index]['name'],
                            style: const TextStyle(color: Colors.white),
                          ),
                        ),
                      ),
                      onChanged: _isRunning
                          ? null
                          : (val) => setState(() => _selectedTechIndex = val!),
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  decoration: BoxDecoration(
                    color: appTheme.cardColor,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: activeColor.withValues(alpha: 0.4),
                    ),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<int>(
                      value: _selectedTrackIndex,
                      isExpanded: true,
                      dropdownColor: appTheme.cardColor,
                      icon: Icon(Icons.music_note, color: activeColor),
                      items: List.generate(
                        _musicTracks.length,
                        (index) => DropdownMenuItem(
                          value: index,
                          child: Text(
                            _musicTracks[index]['name']!,
                            style: const TextStyle(color: Colors.white),
                          ),
                        ),
                      ),
                      onChanged: _isRunning
                          ? null
                          : (val) => setState(() => _selectedTrackIndex = val!),
                    ),
                  ),
                ),
                const SizedBox(height: 24),
                Center(
                  child: SizedBox(
                    width: 230,
                    height: 230,
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        Container(
                          width: 220,
                          height: 220,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            border: Border.all(
                              color: activeColor.withValues(alpha: 0.15),
                              width: 1.5,
                            ),
                          ),
                        ),
                        AnimatedContainer(
                          duration: Duration(milliseconds: _phaseDurationMs),
                          curve: Curves.easeInOut,
                          width: 220 * _circleScale,
                          height: 220 * _circleScale,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: activeColor.withValues(alpha: 0.18),
                            border: Border.all(color: activeColor, width: 3),
                            boxShadow: [
                              BoxShadow(
                                color: activeColor.withValues(
                                  alpha: _isRunning ? 0.5 : 0.2,
                                ),
                                blurRadius: 30,
                                spreadRadius: 4,
                              ),
                            ],
                          ),
                        ),
                        Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              _phaseText,
                              style: const TextStyle(
                                fontSize: 18,
                                fontWeight: FontWeight.bold,
                                letterSpacing: 2,
                                color: Colors.white,
                              ),
                            ),
                            if (_isRunning) ...[
                              const SizedBox(height: 4),
                              Text(
                                '$_phaseSecondsLeft',
                                style: TextStyle(
                                  fontSize: 32,
                                  fontWeight: FontWeight.w300,
                                  color: activeColor,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 22),
                const Text(
                  'Цільовий час',
                  style: TextStyle(color: Colors.white70, fontSize: 14),
                ),
                const SizedBox(height: 8),
                Row(
                  children: durations.map((mins) {
                    final isSelected = _selectedDurationMinutes == mins;
                    return Expanded(
                      child: Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 4),
                        child: ChoiceChip(
                          label: Center(
                            child: Text(mins == 0 ? '∞' : '$mins хв'),
                          ),
                          selected: isSelected,
                          selectedColor: activeColor.withValues(alpha: 0.25),
                          backgroundColor: appTheme.cardColor,
                          labelStyle: TextStyle(
                            color: isSelected ? activeColor : Colors.white70,
                            fontWeight: FontWeight.bold,
                          ),
                          side: BorderSide(
                            color: isSelected ? activeColor : Colors.white12,
                          ),
                          onSelected: _isRunning
                              ? null
                              : (_) => setState(
                                  () => _selectedDurationMinutes = mins,
                                ),
                        ),
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 16),
                const Text(
                  'Сигнали',
                  style: TextStyle(color: Colors.white70, fontSize: 14),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: _signals.map((sig) {
                    final isSelected = _selectedSignalId == sig['id'];
                    return ChoiceChip(
                      label: Text(
                        sig['name']!,
                        style: const TextStyle(fontSize: 13),
                      ),
                      selected: isSelected,
                      selectedColor: activeColor.withValues(alpha: 0.25),
                      backgroundColor: appTheme.cardColor,
                      labelStyle: TextStyle(
                        color: isSelected ? activeColor : Colors.white70,
                      ),
                      side: BorderSide(
                        color: isSelected ? activeColor : Colors.white12,
                      ),
                      onSelected: (_) {
                        setState(() => _selectedSignalId = sig['id']!);
                        _playSignal();
                      },
                    );
                  }).toList(),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    if (_selectedDurationMinutes > 0)
                      FilterChip(
                        label: Text('На $_selectedDurationMinutes-й хв'),
                        selected: _signalAtEnd,
                        selectedColor: activeColor.withValues(alpha: 0.2),
                        checkmarkColor: activeColor,
                        onSelected: (val) => setState(() => _signalAtEnd = val),
                      ),
                    ..._customSignalMinutes.map(
                      (m) => Chip(
                        label: Text(
                          '$m хв',
                          style: TextStyle(
                            color: activeColor,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        backgroundColor: appTheme.cardColor,
                        deleteIconColor: Colors.redAccent,
                        onDeleted: () =>
                            setState(() => _customSignalMinutes.remove(m)),
                      ),
                    ),
                    ActionChip(
                      avatar: Icon(
                        Icons.add_alarm,
                        size: 18,
                        color: activeColor,
                      ),
                      label: Text(
                        'Додати хвилину',
                        style: TextStyle(
                          color: activeColor,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      backgroundColor: activeColor.withValues(alpha: 0.15),
                      side: BorderSide(color: activeColor),
                      onPressed: _addCustomMinuteDialog,
                    ),
                  ],
                ),
                const SizedBox(height: 22),
                SizedBox(
                  width: double.infinity,
                  height: 56,
                  child: ElevatedButton.icon(
                    onPressed: _isRunning ? _stopBreathing : _startBreathing,
                    style: ElevatedButton.styleFrom(
                      backgroundColor: _isRunning
                          ? Colors.redAccent.withValues(alpha: 0.2)
                          : activeColor,
                      foregroundColor: _isRunning
                          ? Colors.redAccent
                          : Colors.black,
                      side: _isRunning
                          ? const BorderSide(color: Colors.redAccent, width: 2)
                          : null,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(16),
                      ),
                    ),
                    icon: Icon(
                      _isRunning
                          ? Icons.stop_rounded
                          : Icons.play_arrow_rounded,
                      size: 28,
                    ),
                    label: Text(
                      _isRunning ? 'ЗУПИНИТИ' : 'ПОЧАТИ ДИХАННЯ',
                      style: const TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.bold,
                        letterSpacing: 1.2,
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
