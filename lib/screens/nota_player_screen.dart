import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../api/api.dart';
import '../api/songbook_models.dart';
import '../i18n.dart';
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
    await Navigator.of(context, rootNavigator: true).push(MaterialPageRoute<void>(builder: (_) => NotaPlayerScreen(bookCode: bookCode, song: song)));
  } else {
    await showMidiSheet(context, bookCode: bookCode, song: song);
  }
}

class NotaPlayerScreen extends StatefulWidget {
  const NotaPlayerScreen({super.key, required this.bookCode, required this.song});

  final String bookCode;
  final Song song;

  @override
  State<NotaPlayerScreen> createState() => _NotaPlayerScreenState();
}

class _NotaPlayerScreenState extends State<NotaPlayerScreen> {
  late final WebViewController _web;
  bool _loading = true;
  bool _failed = false;

  String get _url => '${Api.siteUrl}/embed/songbook/${Uri.encodeComponent(widget.bookCode)}/${widget.song.number}/notes?lang=${LangService.instance.lang}';

  @override
  void initState() {
    super.initState();
    context.read<PlayerService>().player.pause();
    _web = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setNavigationDelegate(NavigationDelegate(
        onPageFinished: (_) {
          if (mounted) setState(() => _loading = false);
        },
        onWebResourceError: (error) {
          if (error.isForMainFrame == true && mounted) setState(() => _failed = true);
        },
        onHttpError: (error) {
          if (error.request?.uri.toString() == _url && mounted) setState(() => _failed = true);
        },
        onNavigationRequest: (request) {
          if (request.url.startsWith(_url) || !request.isMainFrame) return NavigationDecision.navigate;
          openExternal(context, request.url);
          return NavigationDecision.prevent;
        },
      ))
      ..loadRequest(Uri.parse(_url));
  }

  @override
  void dispose() {
    // Звук сторінки не повинен грати після виходу.
    _web.loadRequest(Uri.parse('about:blank'));
    super.dispose();
  }

  void _simple() {
    final nav = Navigator.of(context);
    final root = nav.context;
    nav.pop();
    showMidiSheet(root, bookCode: widget.bookCode, song: widget.song);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: ScreenTitle('${widget.song.number}. ${widget.song.title}'),
          actions: [
            IconButton(icon: const Icon(Icons.piano), tooltip: tr('Простий мінус без нот'), onPressed: _simple),
          ],
        ),
        body: _failed
            ? Center(
                child: Padding(
                  padding: const EdgeInsets.all(32),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    const Icon(Icons.wifi_off, size: 48),
                    const SizedBox(height: 16),
                    Text(tr('Ноти з програвачем потребують інтернет. Простий мінус працює й без нього.'), textAlign: TextAlign.center),
                    const SizedBox(height: 16),
                    FilledButton(onPressed: _simple, child: Text(tr('Простий мінус без нот'))),
                  ]),
                ),
              )
            : Stack(children: [
                WebViewWidget(controller: _web),
                if (_loading) const Center(child: CircularProgressIndicator()),
              ]),
      );
}
