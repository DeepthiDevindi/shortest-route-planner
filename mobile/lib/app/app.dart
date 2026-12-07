import 'package:material_ui/material_ui.dart';

import '../features/home/presentation/home_screen.dart';

class ShortestRoutePlannerApp extends StatelessWidget {
  const ShortestRoutePlannerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Shortest Route Planner',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF176B87)),
      ),
      home: const HomeScreen(),
    );
  }
}
