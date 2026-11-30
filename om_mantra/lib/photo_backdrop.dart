import 'package:flutter/material.dart';
import 'photo_theme.dart';

class PhotoBackdrop extends StatelessWidget {
  final Widget child;
  final double opacity;
  const PhotoBackdrop({super.key, required this.child, this.opacity = 0.28});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<int>(
      valueListenable: photoTheme,
      builder: (context, _, __) {
        return Stack(
          fit: StackFit.expand,
          children: [
            Image.asset(
              photoTheme.currentPhoto,
              fit: BoxFit.cover,
              errorBuilder: (_, __, ___) =>
                  Container(color: Theme.of(context).scaffoldBackgroundColor),
            ),
            Container(color: Colors.black.withValues(alpha: opacity)),
            child,
          ],
        );
      },
    );
  }
}
