import 'package:firebase_core/firebase_core.dart';
import 'firebase_options.dart';
import 'dart:io';
import 'package:window_manager/window_manager.dart';
import 'package:flutter/services.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import 'themes_screen.dart';
import 'breathing_screen.dart';
import 'sleep_screen.dart';
import 'progress_screen.dart';
import 'app_theme.dart';
import 'photo_theme.dart';
import 'photo_backdrop.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (Platform.isAndroid || Platform.isIOS) {
    await Firebase.initializeApp(
      options: DefaultFirebaseOptions.currentPlatform,
    );
  }
  if (Platform.isLinux || Platform.isWindows || Platform.isMacOS) {
    await windowManager.ensureInitialized();
    await windowManager.waitUntilReadyToShow(
      const WindowOptions(
        fullScreen: true,
        titleBarStyle: TitleBarStyle.hidden,
      ),
      () async {
        await windowManager.show();
        await windowManager.setFullScreen(true);
      },
    );
  }
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      systemNavigationBarColor: Colors.transparent,
    ),
  );
  runApp(const MeditationApp());
}

class MeditationApp extends StatelessWidget {
  const MeditationApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Neon Zen 2.0',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark().copyWith(
        scaffoldBackgroundColor: appTheme.bgColor,
        colorScheme: ColorScheme.dark(
          primary: appTheme.primary,
          secondary: appTheme.secondary,
          surface: appTheme.cardColor,
        ),
      ),
      home: const MainNavigationScreen(),
    );
  }
}

class MainNavigationScreen extends StatefulWidget {
  const MainNavigationScreen({super.key});

  @override
  State<MainNavigationScreen> createState() => _MainNavigationScreenState();
}

class _MainNavigationScreenState extends State<MainNavigationScreen> {
  int _selectedIndex = 0;

  final List<Widget> _screens = [
    const HomeScreen(),
    const ThemesMeditationScreen(),
    const BreathingScreen(),
    const SleepScreen(),
    const ProgressScreen(),
  ];

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<bool>(
      valueListenable: appTheme,
      builder: (context, _, __) {
        final primary = appTheme.primary;
        return Scaffold(
          body: _screens[_selectedIndex],
          bottomNavigationBar: Container(
            decoration: BoxDecoration(
              border: Border(
                top: BorderSide(
                  color: primary.withValues(alpha: 0.2),
                  width: 1,
                ),
              ),
            ),
            child: NavigationBar(
              backgroundColor: appTheme.navColor,
              indicatorColor: primary.withValues(alpha: 0.2),
              selectedIndex: _selectedIndex,
              onDestinationSelected: (index) =>
                  setState(() => _selectedIndex = index),
              destinations: [
                NavigationDestination(
                  icon: const Icon(Icons.spa_outlined),
                  selectedIcon: Icon(Icons.spa, color: primary),
                  label: 'Головна',
                ),
                NavigationDestination(
                  icon: const Icon(Icons.forest_outlined),
                  selectedIcon: Icon(Icons.forest, color: primary),
                  label: 'Теми',
                ),
                NavigationDestination(
                  icon: const Icon(Icons.lens_blur_outlined),
                  selectedIcon: Icon(Icons.lens_blur, color: primary),
                  label: 'Дихання',
                ),
                NavigationDestination(
                  icon: const Icon(Icons.nightlight_outlined),
                  selectedIcon: Icon(Icons.nightlight, color: primary),
                  label: 'Сон',
                ),
                NavigationDestination(
                  icon: const Icon(Icons.bar_chart_outlined),
                  selectedIcon: Icon(Icons.bar_chart, color: primary),
                  label: 'Прогрес',
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen>
    with SingleTickerProviderStateMixin {
  final AudioPlayer _bgPlayer = AudioPlayer();
  bool _isPlaying = false;
  int _currentQuoteIndex = 0;
  double _quoteOpacity = 1.0;
  Timer? _quoteTimer;
  late AnimationController _pulseController;

  final List<Map<String, String>> _quotes = [
    {
      'text':
          '«Медитація — це не втеча від реальності, а зустріч із нею віч-на-віч у повному спокої.»',
      'author': 'Тхіть Нят Хань',
    },
    {
      'text':
          '«Зроби глибокий вдих. Відпусти все, що ти не можеш контролювати прямо зараз.»',
      'author': 'Хвилина тиші',
    },
    {
      'text':
          '«Тиша всередині тебе завжди глибша за будь-який шум зовнішнього світу.»',
      'author': 'Екхарт Толле',
    },
    {
      'text':
          '«Спокійний розум приносить внутрішню силу та впевненість у собі.»',
      'author': 'Далай-лама',
    },
    {
      'text':
          '«Кожен видих звільняє місце для нового спокою та ясності думок.»',
      'author': 'Практика усвідомленості',
    },
  ];

  @override
  void initState() {
    super.initState();
    photoTheme.load();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 4),
    )..repeat(reverse: true);
    _startSmoothQuoteCycle();
    _initBackgroundMusic();
  }

  void _startSmoothQuoteCycle() {
    _quoteTimer = Timer.periodic(const Duration(seconds: 7), (timer) async {
      if (!mounted) return;
      setState(() => _quoteOpacity = 0.0);
      await Future.delayed(const Duration(milliseconds: 1200));
      if (!mounted) return;
      setState(
        () => _currentQuoteIndex = (_currentQuoteIndex + 1) % _quotes.length,
      );
      await Future.delayed(const Duration(milliseconds: 100));
      if (!mounted) return;
      setState(() => _quoteOpacity = 1.0);
    });
  }

  Future<void> _initBackgroundMusic() async {
    try {
      await _bgPlayer.setReleaseMode(ReleaseMode.loop);
      await _bgPlayer.setVolume(0.3);
      await _bgPlayer.play(AssetSource('audio/music/ambient_home.mp3'));
      if (mounted) setState(() => _isPlaying = true);
    } catch (e) {
      debugPrint('Фоновий трек ще не додано: $e');
    }
  }

  Future<void> _toggleMusic() async {
    if (_isPlaying) {
      await _bgPlayer.pause();
      setState(() => _isPlaying = false);
    } else {
      try {
        await _bgPlayer.play(AssetSource('audio/music/ambient_home.mp3'));
        setState(() => _isPlaying = true);
      } catch (e) {
        debugPrint('Помилка відтворення фону');
      }
    }
  }

  @override
  void dispose() {
    _pulseController.dispose();
    _quoteTimer?.cancel();
    _bgPlayer.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final currentQuote = _quotes[_currentQuoteIndex];
    final primary = appTheme.primary;
    final secondary = appTheme.secondary;

    return PhotoBackdrop(
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 24.0, vertical: 16.0),
          child: Column(
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    'NEON ZEN 2.0',
                    style: TextStyle(
                      fontSize: 19,
                      fontWeight: FontWeight.bold,
                      letterSpacing: 2.5,
                      color: primary,
                      shadows: [
                        Shadow(
                          color: primary.withValues(alpha: 0.6),
                          blurRadius: 12,
                        ),
                      ],
                    ),
                  ),
                  Row(
                    children: [
                      Container(
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(
                            color: primary.withValues(alpha: 0.5),
                          ),
                        ),
                        child: IconButton(
                          onPressed: () async => photoTheme.next(),
                          icon: Icon(Icons.palette_outlined, color: primary),
                          tooltip: 'Змінити тему',
                        ),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(
                            color: primary.withValues(alpha: 0.5),
                          ),
                        ),
                        child: IconButton(
                          onPressed: _toggleMusic,
                          icon: Icon(
                            _isPlaying ? Icons.volume_up : Icons.volume_off,
                            color: primary,
                          ),
                          tooltip: _isPlaying
                              ? 'Вимкнути фонову музику'
                              : 'Увімкнути фонову музику',
                        ),
                      ),
                      if (Platform.isLinux ||
                          Platform.isWindows ||
                          Platform.isMacOS) ...[
                        const SizedBox(width: 8),
                        Container(
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            border: Border.all(
                              color: primary.withValues(alpha: 0.5),
                            ),
                          ),
                          child: IconButton(
                            onPressed: () async {
                              bool isFull = await windowManager.isFullScreen();
                              await windowManager.setFullScreen(!isFull);
                            },
                            icon: Icon(Icons.fullscreen_exit, color: primary),
                            tooltip: 'Повний екран / Вікно',
                          ),
                        ),
                      ],
                      const SizedBox(width: 8),
                      Container(
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(
                            color: Colors.redAccent.withValues(alpha: 0.6),
                          ),
                        ),
                        child: IconButton(
                          onPressed: () {
                            if (Platform.isLinux ||
                                Platform.isWindows ||
                                Platform.isMacOS) {
                              exit(0);
                            } else {
                              SystemNavigator.pop();
                            }
                          },
                          icon: const Icon(
                            Icons.power_settings_new,
                            color: Colors.redAccent,
                          ),
                          tooltip: 'Закрити додаток',
                        ),
                      ),
                    ],
                  ),
                ],
              ),
              const Spacer(),
              AnimatedBuilder(
                animation: _pulseController,
                builder: (context, child) {
                  final glow = 15.0 + (_pulseController.value * 25.0);
                  return Container(
                    width: 150,
                    height: 150,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: appTheme.navColor,
                      border: Border.all(color: primary, width: 2),
                      boxShadow: [
                        BoxShadow(
                          color: primary.withValues(alpha: 0.35),
                          blurRadius: glow,
                          spreadRadius: 2,
                        ),
                        BoxShadow(
                          color: secondary.withValues(alpha: 0.25),
                          blurRadius: glow * 1.5,
                          spreadRadius: 4,
                        ),
                      ],
                    ),
                    child: Icon(
                      Icons.self_improvement,
                      size: 68,
                      color: primary,
                    ),
                  );
                },
              ),
              const SizedBox(height: 36),
              SizedBox(
                height: 160,
                child: AnimatedOpacity(
                  opacity: _quoteOpacity,
                  duration: const Duration(milliseconds: 1200),
                  curve: Curves.easeInOut,
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text(
                        currentQuote['text']!,
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 19,
                          height: 1.5,
                          fontStyle: FontStyle.italic,
                          color: Colors.white,
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        '— ${currentQuote['author']!}',
                        style: TextStyle(
                          fontSize: 14,
                          color: secondary,
                          fontWeight: FontWeight.w600,
                          letterSpacing: 1.0,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const Spacer(),
              Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(30),
                  boxShadow: [
                    BoxShadow(
                      color: primary.withValues(alpha: 0.3),
                      blurRadius: 18,
                      spreadRadius: 1,
                    ),
                  ],
                ),
                child: ElevatedButton.icon(
                  onPressed: () {
                    final navState = context
                        .findAncestorStateOfType<_MainNavigationScreenState>();
                    navState?.setState(() => navState._selectedIndex = 1);
                  },
                  style: ElevatedButton.styleFrom(
                    backgroundColor: primary,
                    foregroundColor: Colors.black,
                    padding: const EdgeInsets.symmetric(
                      horizontal: 32,
                      vertical: 16,
                    ),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(30),
                    ),
                  ),
                  icon: const Icon(Icons.play_arrow_rounded, size: 26),
                  label: const Text(
                    'ПОЧАТИ МЕДИТАЦІЮ',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.bold,
                      letterSpacing: 1.1,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              const Text(
                'Автор проекту: Євген Гертер',
                style: TextStyle(
                  color: Colors.white38,
                  fontSize: 12,
                  letterSpacing: 1.2,
                ),
              ),
              const SizedBox(height: 8),
            ],
          ),
        ),
      ),
    );
  }
}
