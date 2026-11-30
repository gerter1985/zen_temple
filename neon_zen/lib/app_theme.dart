import 'package:flutter/material.dart';

class AppThemeNotifier extends ValueNotifier<bool> {
  AppThemeNotifier() : super(false);

  bool get isBuddhist => false;
  Color get bgColor => const Color(0xFF07070D);
  Color get cardColor => const Color(0xFF12121F);
  Color get navColor => const Color(0xFF0B0B14);
  Color get primary => const Color(0xFF00F5D4);
  Color get secondary => const Color(0xFF9B5DE5);
}

final appTheme = AppThemeNotifier();
