import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:church/api/models.dart';
import 'package:church/screens/more_screen.dart';
import 'package:church/services/updater.dart';

void main() {
  group('опис випуску у вікні оновлення', () {
    test('лише частина до ---, без розмітки', () {
      const body = 'Коротко про **нове**.\n\n- пункт один\n- `код` і [посилання](https://example.com)\n\n---\n\n## Подробиці\n\nДовгий текст';
      // Як і plainNotes на сайті: порожній рядок перед списком зливається з пунктом.
      expect(plainNotes(body), 'Коротко про нове.\n• пункт один\n• код і посилання');
    });

    test('без --- — увесь текст, заголовки без решіток', () {
      expect(plainNotes('## Що нового\n\nТекст'), 'Що нового\n\nТекст');
    });

    test('задовгий — обрізається по рядку з «…»', () {
      final body = List.generate(100, (i) => 'рядок $i').join('\n');
      final out = plainNotes(body, max: 100);
      expect(out.length, lessThanOrEqualTo(101));
      expect(out.endsWith('…'), isTrue);
    });
  });

  group('меню сайту в застосунку', () {
    test('розбір відповіді сайту', () {
      final menu = MenuEntry.listFrom([
        {'label': 'Головна', 'href': '/'},
        {
          'label': 'Проповіді',
          'href': '/videos',
          'children': [
            {'label': 'Серії', 'href': '/videos/series'},
            {'label': '', 'href': '/x'},
          ],
        },
        'сміття',
      ]);
      expect(menu.map((e) => e.label), ['Головна', 'Проповіді']);
      expect(menu[1].children.map((e) => e.href), ['/videos/series']);
    });

    test('що відкриває пункт', () {
      // Головна, ефір, сам застосунок, пожертва, сповіщення — у меню застосунку вже є окремо.
      for (final href in ['/', '', '/live', '/app', '/contacts#donate', '/notifications']) {
        expect(menuTarget(href), isNull, reason: href);
      }
      // Свої екрани застосунку.
      for (final href in ['/news', '/articles', '/photos', '/videos', '/videos/series', '/sermons', '/player', '/bible', '/songbook', '/notes', '/contacts']) {
        expect(menuTarget(href)?.external, isFalse, reason: href);
      }
      // Чого в застосунку немає — сторінка сайту.
      expect(menuTarget('/about')?.external, isTrue);
      expect(menuTarget('/about')?.icon, Icons.church_outlined);
      expect(menuTarget('/programs')?.external, isTrue);
      expect(menuTarget('/new-page')?.external, isTrue);
      expect(menuTarget('https://example.com')?.external, isTrue);
    });
  });
}
