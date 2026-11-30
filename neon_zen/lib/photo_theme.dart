import 'dart:async';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

const List<String> backgroundPhotos = [
  'assets/backgrounds/bg_1.jpg',
  'assets/backgrounds/bg_2.jpg',
  'assets/backgrounds/bg_3.jpg',
  'assets/backgrounds/bg_4.jpg',
  'assets/backgrounds/bg_5.jpg',
  'assets/backgrounds/bg_6.jpg',
  'assets/backgrounds/bg_7.jpg',
  'assets/backgrounds/bg_8.jpg',
  'assets/backgrounds/bg_9.jpg',
];

const List<String> backgroundNames = [
  'Будда у світінні',
  'Монах біля водоспаду',
  'Йога біля води',
  'Будда в темряві',
  'Будда золотий',
  'Будда',
  'Будда під зорями',
  'Будда у скелях',
  'Силует медитації',
];

class PhotoThemeNotifier extends ValueNotifier<int> {
  static const String _key = 'photo_theme_index';

  PhotoThemeNotifier() : super(0);

  int get index => value;

  String get currentPhoto =>
      backgroundPhotos[value.clamp(
        0,
        backgroundPhotos.isEmpty ? 0 : backgroundPhotos.length - 1,
      )];

  Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getInt(_key) ?? 0;
    value = saved.clamp(0, backgroundPhotos.length - 1);
  }

  Future<void> setIndex(int i) async {
    if (backgroundPhotos.isEmpty) return;
    value = i.clamp(0, backgroundPhotos.length - 1);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt(_key, value);
  }

  Future<void> next() async {
    if (backgroundPhotos.isEmpty) return;
    await setIndex((value + 1) % backgroundPhotos.length);
  }
}

final photoTheme = PhotoThemeNotifier();
