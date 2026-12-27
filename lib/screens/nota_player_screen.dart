import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../api/songbook_models.dart';
import '../i18n.dart';
import '../services/nota_page.dart';
import '../services/player.dart';
import '../widgets/common.dart';
import '../widgets/midi_sheet.dart';

/// «Мінус» пісні з нотами — повний програвач сайту у вбудованому вікні: партії з
/// інструментами, «Місце гри», тональність, темп (той самий, що на сторінці пісні).
/// Потрібен інтернет; без нього лишається «Простий мінус» власним синтезатором.
Future<void> openSongMinus(BuildContext context, {required String bookCode, required Song song}) async {
  var nota = song.nota;
  if (nota == null) {
    // Збірник у телефоні записаний ще без позначки — спитаємо сайт про одну пісню.
    try {
      final j = await context.read<Api>().getJson('${Api.base}/songbook/${Uri.encodeComponent(bookCode)}/${song.number}').timeout(const Duration(seconds: 4));
      nota = j['nota'] == true;
    } catch (_) {
      nota = false;
    }
  }
  if (!context.mounted) return;
  if (nota) {
    await _openPlayer(
      context,
      title: '${song.number}. ${song.title}',
      url: '${Api.siteUrl}/embed/songbook/${Uri.encodeComponent(bookCode)}/${song.number}/notes?lang=${LangService.instance.lang}',
      onSimple: (context) => showMidiSheet(context, bookCode: bookCode, song: song),
    );
  } else {
    await showMidiSheet(context, bookCode: bookCode, song: song);
  }
}

/// Твір із розділу «Ноти» — той самий програвач сайту. Назву показує застосунок (app=1).
Future<void> openSheetPlayer(BuildContext context, SheetMusic sheet) =>
    _openPlayer(context, title: sheet.title, url: '${sheet.player}?lang=${LangService.instance.lang}&app=1');

Future<void> _openPlayer(BuildContext context, {required String title, required String url, void Function(BuildContext)? onSimple}) =>
    Navigator.of(context, rootNavigator: true).push(MaterialPageRoute<void>(builder: (_) => NotaPlayerScreen(title: title, url: url, onSimple: onSimple)));

class NotaPlayerScreen extends StatefulWidget {
  const NotaPlayerScreen({super.key, required this.title, required this.url, this.onSimple});

  final String title;

  /// Сторінка сайту з програвачем (/embed/…).
  final String url;

  /// «Простий мінус» власним синтезатором — працює й без інтернету; null — для цих нот його немає.
  final void Function(BuildContext context)? onSimple;

  @override
  State<NotaPlayerScreen> createState() => _NotaPlayerScreenState();
}

class _NotaPlayerScreenState extends State<NotaPlayerScreen> {
  late final WebViewController _web;
  bool _loading = true;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    context.read<PlayerService>().player.pause();
    _web = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..addJavaScriptChannel('NotaApp', onMessageReceived: (message) => _onRequest(NotaRequest.parse(message.message)))
      ..setNavigationDelegate(NavigationDelegate(
        onPageFinished: (_) {
          if (mounted) setState(() => _loading = false);
        },
        onWebResourceError: (error) {
          if (error.isForMainFrame == true && mounted) setState(() => _failed = true);
        },
        onHttpError: (error) {
          if (error.request?.uri.toString() == widget.url && mounted) setState(() => _failed = true);
        },
        onNavigationRequest: (request) {
          if (request.url.startsWith(widget.url) || !request.isMainFrame) return NavigationDecision.navigate;
          openExternal(context, request.url);
          return NavigationDecision.prevent;
        },
      ))
      ..loadRequest(Uri.parse(widget.url));
  }

  /// Прохання сторінки: не гасити екран, поки грає, і віддати файл нот.
  Future<void> _onRequest(NotaRequest? request) async {
    if (!mounted) return;
    if (request?.screen case final on?) await keepScreenOn(on);
    if (request?.file case final file?) {
      try {
        await SharePlus.instance.share(ShareParams(files: [XFile.fromData(file.bytes, mimeType: file.type)], fileNameOverrides: [file.name]));
      } catch (_) {
        if (mounted) showSnack(context, tr('Не вдалося зберегти файл'));
      }
    }
  }

  @override
  void dispose() {
    // Звук сторінки не повинен грати після виходу, а екран — світитись.
    _web.loadRequest(Uri.parse('about:blank'));
    keepScreenOn(false);
    super.dispose();
  }

  void _simple() {
    final nav = Navigator.of(context);
    final root = nav.context;
    nav.pop();
    widget.onSimple?.call(root);
  }

  void _retry() {
    setState(() {
      _failed = false;
      _loading = true;
    });
    _web.loadRequest(Uri.parse(widget.url));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: ScreenTitle(widget.title),
          actions: [
            if (widget.onSimple != null) IconButton(icon: const Icon(Icons.piano), tooltip: tr('Простий мінус без нот'), onPressed: _simple),
          ],
        ),
        body: _failed
            ? Center(
                child: Padding(
                  padding: const EdgeInsets.all(32),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    const Icon(Icons.wifi_off, size: 48),
                    const SizedBox(height: 16),
                    Text(
                      widget.onSimple == null ? tr('Ноти з програвачем потребують інтернет.') : tr('Ноти з програвачем потребують інтернет. Простий мінус працює й без нього.'),
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 16),
                    FilledButton.icon(onPressed: _retry, icon: const Icon(Icons.refresh), label: Text(tr('Спробувати ще раз'))),
                    if (widget.onSimple != null) ...[
                      const SizedBox(height: 8),
                      OutlinedButton.icon(onPressed: _simple, icon: const Icon(Icons.piano), label: Text(tr('Простий мінус без нот'))),
                    ],
                  ]),
                ),
              )
            : Stack(children: [
                WebViewWidget(controller: _web),
                if (_loading) const Center(child: CircularProgressIndicator()),
              ]),
      );
}
