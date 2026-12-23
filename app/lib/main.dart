import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'game_controller.dart';
import 'ui/card_view.dart';
import 'ui/game_screen.dart';
import 'ui/theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  // La mesa está pensada para jugar en vertical.
  SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.light,
      statusBarBrightness: Brightness.dark,
      systemNavigationBarColor: panel,
      systemNavigationBarIconBrightness: Brightness.light,
    ),
  );
  runApp(const QuinquisApp());
}

class QuinquisApp extends StatefulWidget {
  const QuinquisApp({super.key});

  @override
  State<QuinquisApp> createState() => _QuinquisAppState();
}

class _QuinquisAppState extends State<QuinquisApp> {
  final controller = GameController();
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    precacheCards(context);
    controller.start();
  }

  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Quinquis',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      // La mesa tiene medidas fijas: se respeta el tamaño de letra del sistema
      // hasta un punto en el que todo sigue cabiendo.
      builder: (context, child) => MediaQuery.withClampedTextScaling(
        maxScaleFactor: 1.3,
        child: child!,
      ),
      home: GameScreen(controller: controller),
    );
  }
}
