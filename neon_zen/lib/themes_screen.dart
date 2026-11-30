import 'dart:async';
import 'dart:math';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import 'progress_screen.dart';
import 'app_theme.dart';
import 'photo_backdrop.dart';

class ThemesMeditationScreen extends StatefulWidget {
  const ThemesMeditationScreen({super.key});

  @override
  State<ThemesMeditationScreen> createState() => _ThemesMeditationScreenState();
}

class _ThemesMeditationScreenState extends State<ThemesMeditationScreen>
    with SingleTickerProviderStateMixin {
  final List<Map<String, dynamic>> _themes = [
    {
      'id': 'forest',
      'image': 'assets/images/forest.jpg',
      'name': 'Ліс',
      'icon': Icons.forest,
      'color': const Color(0xFF00F5D4),
      'variants': [
        {'label': 'Ліс 1', 'file': 'audio/themes/forest_1.mp3'},
        {'label': 'Ліс 2', 'file': 'audio/themes/forest_2.mp3'},
        {'label': 'Ліс 3', 'file': 'audio/themes/forest_3.mp3'},
      ],
    },
    {
      'id': 'rain',
      'image': 'assets/images/rain.jpg',
      'name': 'Дощ',
      'icon': Icons.water_drop,
      'color': const Color(0xFF00BBF9),
      'variants': [
        {'label': 'Дощ 1', 'file': 'audio/themes/rain_1.mp3'},
        {'label': 'Дощ 2', 'file': 'audio/themes/rain_2.mp3'},
        {'label': 'Дощ 3', 'file': 'audio/themes/rain_3.mp3'},
      ],
    },
    {
      'id': 'monastery',
      'image': 'assets/images/monastery.jpg',
      'name': 'Монастир',
      'icon': Icons.temple_buddhist,
      'color': const Color(0xFF9B5DE5),
      'variants': [
        {'label': 'Монастир 1', 'file': 'audio/themes/monastery_1.mp3'},
        {'label': 'Монастир 2', 'file': 'audio/themes/monastery_2.mp3'},
      ],
    },
    {
      'id': 'bonfire',
      'image': 'assets/images/bonfire.jpg',
      'name': 'Багаття',
      'icon': Icons.local_fire_department,
      'color': const Color(0xFFFF7B00),
      'variants': [
        {'label': 'Багаття 1', 'file': 'audio/themes/bonfire_1.mp3'},
        {'label': 'Багаття 2', 'file': 'audio/themes/bonfire_2.mp3'},
      ],
    },
  ];

  final List<Map<String, String>> _signals = [
    {'id': 'gong', 'name': 'Гонг', 'file': 'audio/bells/gong.mp3'},
    {'id': 'bowl_1', 'name': 'Чаша 1', 'file': 'audio/bells/bowl_1.mp3'},
    {'id': 'bowl_2', 'name': 'Чаша 2', 'file': 'audio/bells/bowl_2.mp3'},
    {'id': 'bell_1', 'name': 'Дзвін 1', 'file': 'audio/bells/bell_1.mp3'},
    {'id': 'bell_2', 'name': 'Дзвін 2', 'file': 'audio/bells/bell_2.mp3'},
  ];

  int _selectedThemeIndex = 0;
  int _selectedVariantIndex = 0;
  int _selectedDurationMinutes = 10;
  String _selectedSignalId = 'gong';
  bool _signalAtEnd = true;
  final List<int> _customSignalMinutes = <int>[];

  bool _isRunning = false;
  int _elapsedSeconds = 0;
  Timer? _timer;

  late AnimationController _animController;
  final AudioPlayer _themePlayer = AudioPlayer();
  final AudioPlayer _bellPlayer = AudioPlayer();
  final AudioPlayer _previewPlayer = AudioPlayer();

  @override
  void initState() {
    super.initState();
    _animController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 3),
    )..repeat();
  }

  @override
  void dispose() {
    _animController.dispose();
    _timer?.cancel();
    _themePlayer.dispose();
    _bellPlayer.dispose();
    _previewPlayer.dispose();
    super.dispose();
  }

  Future<void> _previewVariant(String file) async {
    if (_isRunning) return;
    try {
      await _previewPlayer.stop();
      await _previewPlayer.play(AssetSource(file));
    } catch (e) {
      debugPrint('Помилка предпрослуховування: $file');
    }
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

  Future<void> _startSession() async {
    await _previewPlayer.stop();
    setState(() {
      _isRunning = true;
      _elapsedSeconds = 0;
    });

    final variants =
        _themes[_selectedThemeIndex]['variants'] as List<Map<String, String>>;
    final themeFile = variants[_selectedVariantIndex]['file']!;

    try {
      await _themePlayer.setReleaseMode(ReleaseMode.loop);
      await _themePlayer.setVolume(0.8);
      await _themePlayer.play(AssetSource(themeFile));
    } catch (e) {
      debugPrint('Файл теми не знайдено: $themeFile');
    }

    _timer = Timer.periodic(const Duration(seconds: 1), (timer) {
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
    });
  }

  Future<void> _stopSession() async {
    _timer?.cancel();
    await _themePlayer.stop();
    await Future.delayed(const Duration(milliseconds: 100));
    final sec = _elapsedSeconds;
    setState(() => _isRunning = false);
    if (mounted) {
      await showMoodRatingDialog(
        context,
        practiceType: 'Медитація (${_themes[_selectedThemeIndex]['name']})',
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
          'Додати сигнал на хвилині',
          style: TextStyle(color: Colors.white),
        ),
        content: StatefulBuilder(
          builder: (context, setDialogState) => Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'На $tempMinute-й хвилині практики',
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
    final activeTheme = _themes[_selectedThemeIndex];
    final activeColor = activeTheme['color'] as Color;
    final themeId = activeTheme['id'] as String;
    final variants = activeTheme['variants'] as List<Map<String, String>>;
    final durations = '5,10,15,0'.split(',').map(int.parse).toList();

    return Scaffold(
      backgroundColor: Colors.transparent,
      body: PhotoBackdrop(
        child: Stack(
          children: [
            Positioned.fill(
              child: AnimatedBuilder(
                animation: _animController,
                builder: (context, _) => CustomPaint(
                  painter: ThemeAtmospherePainter(
                    themeId: themeId,
                    progress: _animController.value,
                    color: activeColor,
                    isActive: _isRunning,
                  ),
                ),
              ),
            ),
            SafeArea(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Медитація по темах',
                      style: TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.bold,
                        color: Colors.white,
                      ),
                    ),
                    const SizedBox(height: 16),
                    GridView.builder(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      gridDelegate:
                          const SliverGridDelegateWithFixedCrossAxisCount(
                            crossAxisCount: 2,
                            childAspectRatio: 2.4,
                            crossAxisSpacing: 12,
                            mainAxisSpacing: 12,
                          ),
                      itemCount: _themes.length,
                      itemBuilder: (context, index) {
                        final theme = _themes[index];
                        final isSelected = _selectedThemeIndex == index;
                        final color = theme['color'] as Color;
                        return GestureDetector(
                          onTap: _isRunning
                              ? null
                              : () => setState(() {
                                  _selectedThemeIndex = index;
                                  _selectedVariantIndex = 0;
                                }),
                          child: Container(
                            decoration: BoxDecoration(
                              color: isSelected
                                  ? color.withValues(alpha: 0.22)
                                  : appTheme.cardColor.withValues(alpha: 0.8),
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(
                                color: isSelected ? color : Colors.white12,
                                width: isSelected ? 2 : 1,
                              ),
                            ),
                            clipBehavior: Clip.antiAlias,
                            child: Stack(
                              fit: StackFit.expand,
                              children: [
                                Image.asset(theme['image'], fit: BoxFit.cover),
                                Container(
                                  color: Colors.black.withValues(
                                    alpha: isSelected ? 0.3 : 0.55,
                                  ),
                                ),
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    Icon(
                                      theme['icon'],
                                      color: isSelected
                                          ? color
                                          : Colors.white70,
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      theme['name'],
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontWeight: FontWeight.bold,
                                        fontSize: 16,
                                        shadows: [
                                          Shadow(
                                            color: Colors.black,
                                            blurRadius: 6,
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: List.generate(variants.length, (vIdx) {
                        final isSelected = _selectedVariantIndex == vIdx;
                        return Expanded(
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 4),
                            child: ChoiceChip(
                              label: Center(
                                child: Text(variants[vIdx]['label']!),
                              ),
                              selected: isSelected,
                              selectedColor: activeColor.withValues(
                                alpha: 0.25,
                              ),
                              backgroundColor: appTheme.cardColor,
                              labelStyle: TextStyle(
                                color: isSelected
                                    ? activeColor
                                    : Colors.white70,
                                fontWeight: FontWeight.w600,
                              ),
                              side: BorderSide(
                                color: isSelected
                                    ? activeColor
                                    : Colors.white12,
                              ),
                              onSelected: _isRunning
                                  ? null
                                  : (_) {
                                      setState(
                                        () => _selectedVariantIndex = vIdx,
                                      );
                                      _previewVariant(variants[vIdx]['file']!);
                                    },
                            ),
                          ),
                        );
                      }),
                    ),
                    const SizedBox(height: 22),
                    const Text(
                      'Цільовий час (таймер йде до ручної зупинки)',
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
                              selectedColor: activeColor.withValues(
                                alpha: 0.25,
                              ),
                              backgroundColor: appTheme.cardColor,
                              labelStyle: TextStyle(
                                color: isSelected
                                    ? activeColor
                                    : Colors.white70,
                                fontWeight: FontWeight.bold,
                              ),
                              side: BorderSide(
                                color: isSelected
                                    ? activeColor
                                    : Colors.white12,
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
                    const SizedBox(height: 22),
                    const Text(
                      'Звукові сигнали під час практики',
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
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        if (_selectedDurationMinutes > 0)
                          FilterChip(
                            label: Text('На $_selectedDurationMinutes-й хв'),
                            selected: _signalAtEnd,
                            selectedColor: activeColor.withValues(alpha: 0.25),
                            checkmarkColor: activeColor,
                            onSelected: (val) =>
                                setState(() => _signalAtEnd = val),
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
                            side: BorderSide(
                              color: activeColor.withValues(alpha: 0.5),
                            ),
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
                    const SizedBox(height: 32),
                    Center(
                      child: Column(
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 36,
                              vertical: 16,
                            ),
                            decoration: BoxDecoration(
                              color: appTheme.cardColor.withValues(alpha: 0.9),
                              borderRadius: BorderRadius.circular(24),
                              border: Border.all(color: activeColor, width: 2),
                              boxShadow: [
                                BoxShadow(
                                  color: activeColor.withValues(
                                    alpha: _isRunning ? 0.55 : 0.2,
                                  ),
                                  blurRadius: 24,
                                  spreadRadius: 2,
                                ),
                              ],
                            ),
                            child: Text(
                              _formatTime(_elapsedSeconds),
                              style: TextStyle(
                                fontSize: 48,
                                fontWeight: FontWeight.w300,
                                color: Colors.white,
                                letterSpacing: 4,
                                shadows: [
                                  Shadow(color: activeColor, blurRadius: 15),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(height: 24),
                          SizedBox(
                            width: double.infinity,
                            height: 56,
                            child: ElevatedButton.icon(
                              onPressed: _isRunning
                                  ? _stopSession
                                  : _startSession,
                              style: ElevatedButton.styleFrom(
                                backgroundColor: _isRunning
                                    ? Colors.redAccent.withValues(alpha: 0.2)
                                    : activeColor,
                                foregroundColor: _isRunning
                                    ? Colors.redAccent
                                    : Colors.black,
                                side: _isRunning
                                    ? const BorderSide(
                                        color: Colors.redAccent,
                                        width: 2,
                                      )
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
                                _isRunning
                                    ? 'ЗУПИНИТИ ПРАКТИКУ'
                                    : 'ПОЧАТИ МЕДИТАЦІЮ',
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
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class ThemeAtmospherePainter extends CustomPainter {
  final String themeId;
  final double progress;
  final Color color;
  final bool isActive;

  ThemeAtmospherePainter({
    required this.themeId,
    required this.progress,
    required this.color,
    required this.isActive,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color.withValues(alpha: isActive ? 0.65 : 0.32);
    final rand = Random(42);

    if (themeId == 'rain') {
      paint.strokeWidth = 2.4;
      paint.strokeCap = StrokeCap.round;
      for (int i = 0; i < 65; i++) {
        final x = rand.nextDouble() * size.width;
        final speed = 1.0 + (i % 3);
        final y = ((rand.nextDouble() + progress * speed) % 1.0) * size.height;
        canvas.drawLine(Offset(x, y), Offset(x - 4, y + 24), paint);
      }
    } else if (themeId == 'bonfire') {
      for (int i = 0; i < 50; i++) {
        final baseX = size.width * 0.15 + rand.nextDouble() * size.width * 0.7;
        final sway = sin((progress * 2 * pi) + i) * 24;
        final y =
            size.height -
            (((rand.nextDouble() + progress * 1.0) % 1.0) * size.height * 0.85);
        final radius = 3.0 + rand.nextDouble() * 4.5;
        paint.color = (i % 2 == 0 ? color : const Color(0xFFFFD166)).withValues(
          alpha: isActive ? 0.75 : 0.35,
        );
        canvas.drawCircle(Offset(baseX + sway, y), radius, paint);
      }
    } else if (themeId == 'forest') {
      for (int i = 0; i < 45; i++) {
        final x =
            rand.nextDouble() * size.width + cos((progress * 2 * pi) + i) * 20;
        final y =
            rand.nextDouble() * size.height + sin((progress * 2 * pi) + i) * 20;
        final pulse = (sin(progress * 2 * pi + i) + 1) / 2;
        paint.color = color.withValues(alpha: (isActive ? 0.75 : 0.35) * pulse);
        canvas.drawCircle(Offset(x, y), 4.5, paint);
      }
    } else if (themeId == 'monastery') {
      paint.style = PaintingStyle.stroke;
      paint.strokeWidth = 2.2;
      final center = Offset(size.width / 2, size.height * 0.65);
      for (int i = 0; i < 5; i++) {
        final r = (((progress + i * 0.2) % 1.0) * size.width * 0.75);
        final alpha = (1.0 - (r / (size.width * 0.75))).clamp(0.0, 1.0);
        paint.color = color.withValues(alpha: (isActive ? 0.65 : 0.28) * alpha);
        canvas.drawCircle(center, r, paint);
      }
    }
  }

  @override
  bool shouldRepaint(covariant ThemeAtmospherePainter oldDelegate) => true;
}
