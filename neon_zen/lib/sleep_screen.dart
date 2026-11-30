import 'dart:async';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import 'app_theme.dart';
import 'photo_backdrop.dart';

class SleepScreen extends StatefulWidget {
  const SleepScreen({super.key});

  @override
  State<SleepScreen> createState() => _SleepScreenState();
}

class _SleepScreenState extends State<SleepScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  final AudioPlayer _sleepPlayer = AudioPlayer();

  final List<Map<String, String>> _sleepMusic = [
    {
      'title': 'Колискова нічного неба',
      'duration': '15:00',
      'file': 'audio/sleep_music/sleep_1.mp3',
    },
    {
      'title': 'Глибокий сон (Дельта-хвилі)',
      'duration': '20:00',
      'file': 'audio/sleep_music/sleep_2.mp3',
    },
    {
      'title': 'Шепіт соснового лісу',
      'duration': '18:30',
      'file': 'audio/sleep_music/sleep_3.mp3',
    },
    {
      'title': 'Місячна доріжка на воді',
      'duration': '25:00',
      'file': 'audio/sleep_music/sleep_4.mp3',
    },
    {
      'title': 'Теплий плед та тиша',
      'duration': '12:45',
      'file': 'audio/sleep_music/sleep_5.mp3',
    },
    {
      'title': 'Нічний бриз',
      'duration': '16:20',
      'file': 'audio/sleep_music/sleep_6.mp3',
    },
    {
      'title': 'Зоряна тиша',
      'duration': '19:10',
      'file': 'audio/sleep_music/sleep_7.mp3',
    },
    {
      'title': 'Сон у хмарах',
      'duration': '21:30',
      'file': 'audio/sleep_music/sleep_8.mp3',
    },
    {
      'title': 'Глибокий спокій ночі',
      'duration': '24:00',
      'file': 'audio/sleep_music/sleep_9.mp3',
    },
  ];

  final List<Map<String, String>> _sleepStories = [
    {
      'title': 'Теплі оповідки біля печі',
      'duration': '39:25',
      'file': 'audio/sleep_stories/story_1.mp3',
    },
    {
      'title': 'Легенди тихої ріки',
      'duration': '39:25',
      'file': 'audio/sleep_stories/story_9.mp3',
    },
  ];

  String? _currentTitle;
  String? _currentFile;
  bool _isPlaying = false;
  bool _isLooping = false;

  Duration _position = Duration.zero;
  Duration _duration = Duration.zero;

  int _sleepTimerMinutes = 0; // 0 = вимкнено
  Timer? _autoStopTimer;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);

    _sleepPlayer.onPositionChanged.listen((pos) {
      if (mounted) setState(() => _position = pos);
    });
    _sleepPlayer.onDurationChanged.listen((dur) {
      if (mounted) setState(() => _duration = dur);
    });
    _sleepPlayer.onPlayerComplete.listen((_) {
      if (mounted && !_isLooping) {
        setState(() {
          _isPlaying = false;
          _position = Duration.zero;
        });
      }
    });
  }

  @override
  void dispose() {
    _autoStopTimer?.cancel();
    _tabController.dispose();
    _sleepPlayer.dispose();
    super.dispose();
  }

  Future<void> _playItem(Map<String, String> item, {required bool loop}) async {
    final file = item['file']!;
    try {
      await _sleepPlayer.stop();
      await _sleepPlayer.setReleaseMode(
        loop ? ReleaseMode.loop : ReleaseMode.release,
      );
      await _sleepPlayer.play(AssetSource(file));
      setState(() {
        _currentTitle = item['title'];
        _currentFile = file;
        _isPlaying = true;
        _isLooping = loop;
        _position = Duration.zero;
      });
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            backgroundColor: const Color(0xFF12121F),
            content: Text(
              'Додайте файл $file у папку assets/',
              style: const TextStyle(color: Color(0xFF9B5DE5)),
            ),
            duration: const Duration(seconds: 3),
          ),
        );
      }
    }
  }

  Future<void> _togglePlayPause() async {
    if (_isPlaying) {
      await _sleepPlayer.pause();
      setState(() => _isPlaying = false);
    } else if (_currentFile != null) {
      await _sleepPlayer.resume();
      setState(() => _isPlaying = true);
    }
  }

  Future<void> _stopAudio() async {
    await _sleepPlayer.stop();
    setState(() {
      _isPlaying = false;
      _position = Duration.zero;
    });
  }

  void _setSleepTimer(int minutes) {
    _autoStopTimer?.cancel();
    setState(() => _sleepTimerMinutes = minutes);
    if (minutes > 0) {
      _autoStopTimer = Timer(Duration(minutes: minutes), () {
        _stopAudio();
        if (mounted) setState(() => _sleepTimerMinutes = 0);
      });
    }
  }

  String _formatDuration(Duration d) {
    final mins = d.inMinutes.toString().padLeft(2, '0');
    final secs = (d.inSeconds % 60).toString().padLeft(2, '0');
    return '$mins:$secs';
  }

  @override
  Widget build(BuildContext context) {
    const neonPurple = Color(0xFF9B5DE5);
    const neonCyan = Color(0xFF00F5D4);

    return Scaffold(
      backgroundColor: Colors.transparent,
      body: PhotoBackdrop(
        child: SafeArea(
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Для сну',
                      style: TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.bold,
                        color: Colors.white,
                      ),
                    ),
                    // Кнопка таймера автовыключения
                    PopupMenuButton<int>(
                      color: const Color(0xFF12121F),
                      onSelected: _setSleepTimer,
                      itemBuilder: (context) => [
                        const PopupMenuItem(
                          value: 0,
                          child: Text(
                            'Таймер сну: Вимкнено',
                            style: TextStyle(color: Colors.white70),
                          ),
                        ),
                        const PopupMenuItem(
                          value: 15,
                          child: Text(
                            'Вимкнути через 15 хв',
                            style: TextStyle(color: neonPurple),
                          ),
                        ),
                        const PopupMenuItem(
                          value: 30,
                          child: Text(
                            'Вимкнути через 30 хв',
                            style: TextStyle(color: neonPurple),
                          ),
                        ),
                        const PopupMenuItem(
                          value: 45,
                          child: Text(
                            'Вимкнути через 45 хв',
                            style: TextStyle(color: neonPurple),
                          ),
                        ),
                      ],
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFF12121F),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: _sleepTimerMinutes > 0
                                ? neonPurple
                                : Colors.white24,
                          ),
                        ),
                        child: Row(
                          children: [
                            Icon(
                              Icons.bedtime_outlined,
                              size: 16,
                              color: _sleepTimerMinutes > 0
                                  ? neonPurple
                                  : Colors.white70,
                            ),
                            const SizedBox(width: 6),
                            Text(
                              _sleepTimerMinutes > 0
                                  ? '$_sleepTimerMinutes хв'
                                  : 'Таймер сну',
                              style: TextStyle(
                                fontSize: 13,
                                color: _sleepTimerMinutes > 0
                                    ? neonPurple
                                    : Colors.white70,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // Вкладки: Музика / Історії
              TabBar(
                controller: _tabController,
                indicatorColor: neonPurple,
                labelColor: neonPurple,
                unselectedLabelColor: Colors.white54,
                dividerColor: Colors.white12,
                tabs: const [
                  Tab(icon: Icon(Icons.music_note), text: 'Музика для сну'),
                  Tab(icon: Icon(Icons.auto_stories), text: 'Історії для сну'),
                ],
              ),

              // Списки аудио
              Expanded(
                child: TabBarView(
                  controller: _tabController,
                  children: [
                    _buildAudioList(
                      _sleepMusic,
                      loop: true,
                      accentColor: neonPurple,
                    ),
                    _buildAudioList(
                      _sleepStories,
                      loop: false,
                      accentColor: neonCyan,
                    ),
                  ],
                ),
              ),

              // Нижний неоновый плеер (появляется при выборе трека)
              if (_currentTitle != null)
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 20,
                    vertical: 12,
                  ),
                  decoration: BoxDecoration(
                    color: const Color(0xFF12121F),
                    border: Border(
                      top: BorderSide(
                        color: neonPurple.withValues(alpha: 0.5),
                        width: 1.5,
                      ),
                    ),
                    boxShadow: [
                      BoxShadow(
                        color: neonPurple.withValues(alpha: 0.2),
                        blurRadius: 16,
                      ),
                    ],
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.graphic_eq, color: neonPurple),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              _currentTitle!,
                              style: const TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold,
                                fontSize: 15,
                              ),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          IconButton(
                            onPressed: _togglePlayPause,
                            icon: Icon(
                              _isPlaying
                                  ? Icons.pause_circle_filled
                                  : Icons.play_circle_filled,
                              size: 36,
                              color: neonPurple,
                            ),
                          ),
                          IconButton(
                            onPressed: _stopAudio,
                            icon: const Icon(
                              Icons.stop_circle_outlined,
                              size: 30,
                              color: Colors.white54,
                            ),
                          ),
                        ],
                      ),
                      if (_duration.inSeconds > 0)
                        Row(
                          children: [
                            Text(
                              _formatDuration(_position),
                              style: const TextStyle(
                                fontSize: 11,
                                color: Colors.white54,
                              ),
                            ),
                            Expanded(
                              child: Slider(
                                value: _position.inSeconds.toDouble().clamp(
                                  0,
                                  _duration.inSeconds.toDouble(),
                                ),
                                max: _duration.inSeconds.toDouble(),
                                activeColor: neonPurple,
                                inactiveColor: Colors.white12,
                                onChanged: (val) => _sleepPlayer.seek(
                                  Duration(seconds: val.toInt()),
                                ),
                              ),
                            ),
                            Text(
                              _formatDuration(_duration),
                              style: const TextStyle(
                                fontSize: 11,
                                color: Colors.white54,
                              ),
                            ),
                          ],
                        ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildAudioList(
    List<Map<String, String>> items, {
    required bool loop,
    required Color accentColor,
  }) {
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (context, index) {
        final item = items[index];
        final isSelected = _currentFile == item['file'];
        return ListTile(
          onTap: () => _playItem(item, loop: loop),
          tileColor: isSelected
              ? accentColor.withValues(alpha: 0.15)
              : const Color(0xFF12121F),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: BorderSide(color: isSelected ? accentColor : Colors.white12),
          ),
          leading: CircleAvatar(
            backgroundColor: accentColor.withValues(alpha: 0.2),
            child: Icon(
              isSelected && _isPlaying ? Icons.pause : Icons.play_arrow,
              color: accentColor,
            ),
          ),
          title: Text(
            item['title']!,
            style: const TextStyle(
              color: Colors.white,
              fontWeight: FontWeight.w500,
            ),
          ),
          subtitle: Text(
            loop
                ? 'Зациклена мелодія • ${item['duration']}'
                : 'Аудіоісторія • ${item['duration']}',
            style: const TextStyle(color: Colors.white54, fontSize: 12),
          ),
        );
      },
    );
  }
}
