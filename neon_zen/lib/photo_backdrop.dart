import 'package:flutter/material.dart';
import 'photo_theme.dart';

class PhotoBackdrop extends StatelessWidget {
  final Widget child;

  const PhotoBackdrop({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<int>(
      valueListenable: photoTheme,
      builder: (context, i, _) {
        return Stack(
          children: [
            const Positioned.fill(child: ColoredBox(color: Color(0xFF07070D))),
            Positioned.fill(
              child: AnimatedSwitcher(
                duration: const Duration(milliseconds: 500),
                child: Opacity(
                  key: ValueKey<int>(i),
                  opacity: 0.45,
                  child: Image.asset(
                    backgroundPhotos[i.clamp(0, backgroundPhotos.length - 1)],
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => const SizedBox.expand(),
                  ),
                ),
              ),
            ),
            Positioned.fill(
              child: ColoredBox(
                color: const Color(0xFF07070D).withValues(alpha: 0.35),
              ),
            ),
            Positioned.fill(child: child),
          ],
        );
      },
    );
  }
}
