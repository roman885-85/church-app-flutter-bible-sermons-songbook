import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:church/api/models.dart';
import 'package:church/screens/sheet_screen.dart';
import 'package:church/services/nota_page.dart';
import 'package:church/theme.dart';

void main() {
  group('прохання сторінки програвача', () {
    test('не гасити екран', () {
      expect(NotaRequest.parse('{"screen":true}')?.screen, isTrue);
      expect(NotaRequest.parse('{"screen":false}')?.screen, isFalse);
      expect(NotaRequest.parse('{"screen":true}')?.file, isNull);
    });

    test('файл нот', () {
      final text = jsonEncode({
        'save': {'name': 'О Спаситель! Благодать.mid', 'type': 'audio/midi', 'data': base64Encode(utf8.encode('MThd…'))},
      });
      final file = NotaRequest.parse(text)?.file;
      expect(file?.name, 'О Спаситель! Благодать.mid');
      expect(file?.type, 'audio/midi');
      expect(utf8.decode(file!.bytes), 'MThd…');
    });

    test('тип без параметрів, а без типу — просто файл', () {
      NotaFile? file(String? type) => NotaRequest.parse(jsonEncode({
            'save': {'name': 'a.abc', 'type': type, 'data': 'WDox'},
          }))?.file;
      expect(file('text/vnd.abc;charset=utf-8')?.type, 'text/vnd.abc');
      expect(file(null)?.type, 'application/octet-stream');
    });

    test('чуже чи зіпсоване — нічого', () {
      for (final text in ['', 'не json', '[]', '{}', '{"later":1}', '{"screen":"так"}', '{"save":1}', '{"save":{"name":"a.mid","data":"***"}}', '{"save":{"name":"a.mid"}}', '{"save":{"data":"WDox"}}']) {
        expect(NotaRequest.parse(text), isNull, reason: text);
      }
    });

    test('назва файлу — без шляху й недозволених знаків', () {
      expect(NotaRequest.fileName('../../etc/passwd'), 'etc passwd');
      expect(NotaRequest.fileName('Псалом 23: «Господь»?.mid'), 'Псалом 23 «Господь» .mid');
      expect(NotaRequest.fileName('...'), '');
    });
  });

  test('екран: телефонові кажемо «не гасити» і «як завжди»', () async {
    final binding = TestWidgetsFlutterBinding.ensureInitialized();
    const channel = MethodChannel('ua.com.baptist.church/screen');
    final asked = <Object?>[];
    binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (call) async {
      asked.add([call.method, call.arguments]);
      return null;
    });
    await keepScreenOn(true);
    await keepScreenOn(false);
    binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null);
    expect(asked, [
      ['keepOn', true],
      ['keepOn', false],
    ]);
    // Там, де каналу немає, — просто нічого.
    await keepScreenOn(true);
  });

  group('ноти з програвачем', () {
    Map<String, dynamic> item({String? player}) => {
          'slug': 'psalm-23',
          'title': 'Псалом 23',
          'player': player,
          'files': [
            if (player != null) {'kind': 'midi', 'url': player, 'label': 'Грати ноти (програвач)', 'sizeBytes': 0},
            {'kind': 'midi', 'url': 'https://example.com/psalm-23.mid', 'label': 'MIDI', 'sizeBytes': 2048},
          ],
        };
    const page = 'https://example.com/embed/notes/psalm-23';

    test('адреса програвача — окремо, а не ще одним файлом', () {
      final sheet = SheetMusic.fromJson(item(player: page));
      expect(sheet.player, page);
      expect(sheet.files.map((f) => f.label), ['MIDI']);
    });

    test('грати нічого — порожньо', () {
      final sheet = SheetMusic.fromJson(item());
      expect(sheet.player, '');
      expect(sheet.files.length, 1);
    });

    testWidgets('кнопка «Грати ноти» — лише коли є що грати', (tester) async {
      Widget screen(SheetMusic sheet) => MaterialApp(theme: buildTheme(Brightness.light), home: SheetScreen(sheet: sheet));
      await tester.pumpWidget(screen(SheetMusic.fromJson(item(player: page))));
      expect(find.text('Грати ноти'), findsOneWidget);
      expect(find.textContaining('програвач'), findsNothing);
      await tester.pumpWidget(screen(SheetMusic.fromJson(item())));
      expect(find.text('Грати ноти'), findsNothing);
    });
  });
}
