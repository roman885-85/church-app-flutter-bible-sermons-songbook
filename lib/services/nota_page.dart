import 'dart:convert';

import 'package:flutter/services.dart';

/// Файл нот, який просить зберегти сторінка програвача.
class NotaFile {
  const NotaFile({required this.name, required this.type, required this.bytes});

  final String name;
  final String type;
  final Uint8List bytes;
}

/// Прохання сторінки програвача до застосунку (канал NotaApp): у вбудованому вікні браузерні «не гасити екран» і
/// «зберегти файл» не діють. Сторінка їх просить так (сайт, components/nota/app-window.ts):
///   {"screen": true}                                   — музика грає, екран не гасити; false — далі як завжди;
///   {"save": {"name": "…", "type": "…", "data": "…"}}  — віддати людині файл (data — base64).
class NotaRequest {
  const NotaRequest({this.screen, this.file});

  final bool? screen;
  final NotaFile? file;

  /// null — не наше або зіпсоване повідомлення: новіша сторінка може просити й те, чого ця версія ще не вміє.
  static NotaRequest? parse(String text) {
    try {
      final j = jsonDecode(text);
      if (j is! Map) return null;
      final screen = j['screen'];
      if (screen is bool) return NotaRequest(screen: screen);
      final save = j['save'];
      if (save is! Map) return null;
      final name = fileName((save['name'] ?? '').toString());
      final bytes = base64Decode((save['data'] ?? '').toString());
      if (name.isEmpty || bytes.isEmpty) return null;
      final type = (save['type'] ?? '').toString().split(';').first.trim();
      return NotaRequest(file: NotaFile(name: name, type: type.isEmpty ? 'application/octet-stream' : type, bytes: bytes));
    } on FormatException {
      return null;
    }
  }

  /// Назва файлу без шляху й знаків, яких файлова система не приймає.
  static String fileName(String raw) {
    final name = raw.replaceAll(RegExp(r'[\\/:*?"<>|\x00-\x1f]+'), ' ').replaceAll(RegExp(r'\s+'), ' ');
    return name.replaceFirst(RegExp(r'^[.\s]+'), '').trim();
  }
}

const _screen = MethodChannel('ua.com.baptist.church/screen');

/// Не гасити екран, поки грають ноти: вони перед очима, а руки — на інструменті (MainActivity.kt).
Future<void> keepScreenOn(bool on) async {
  try {
    await _screen.invokeMethod<void>('keepOn', on);
  } on PlatformException {
    // екран гасне, як завжди
  } on MissingPluginException {
    // не Android
  }
}
