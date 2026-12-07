import { useEffect, useMemo, useRef, useState } from 'react';
import { Image, ScrollView, Text, View } from 'react-native';
import { Modal } from '../lib/lockedModal';
import { Pressable } from './Pressable';
import { space, lineHeights, radii, typography } from '../theme/tokens';

import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { SHEET_CLOSE_BLEED, SheetClose } from './SheetClose';
import { Spinner } from './Spinner';
import { segmentBlocks } from '../lib/markdownBlocks';
import { useCachedImage } from '../hooks/useCachedImage';
import { useEndpoint } from '../lib/EndpointContext';
import { useTheme } from '../theme/ThemeContext';
import { parseChart } from '../../../common/chartSpec.mjs';
import { Chart } from './Chart';
import { code } from '../theme/code';
import { ToastHost } from './ToastHost';
import { StreamFade } from './StreamFade';

function MarkdownImage({ path, alt, note, profile, theme }) {
  const { colors, fonts, fontSizes } = theme;
  const { call, endpoint } = useEndpoint();
  const { uri } = useCachedImage(call, endpoint, profile, path);
  const [aspect, setAspect] = useState(16 / 9);
  const [open, setOpen] = useState(false);
  const filename = path.split('/').pop();
  const caption = note ? `${filename} · ${note}` : filename;

  useEffect(() => {
    if (uri) Image.getSize(uri, (w, h) => h && setAspect(w / h), () => {});
  }, [uri]);

  return (
    <View style={{ marginVertical: space.s3 }}>
      <Pressable onPress={() => uri && setOpen(true)} disabled={!uri} accessibilityRole="imagebutton" accessibilityLabel={alt || caption || 'Image'}>
        {uri ? (
          <Image
            source={{ uri }}
            style={{ width: '100%', aspectRatio: aspect, borderRadius: radii.surface, backgroundColor: colors.hover }}
            resizeMode="cover"
            accessibilityLabel={alt}
          />
        ) : (
          <View style={{ height: 160, borderRadius: radii.surface, backgroundColor: colors.hover, alignItems: 'center', justifyContent: 'center' }}>
            <Spinner color={colors.ink3} />
          </View>
        )}
      </Pressable>
      <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3, marginTop: space.s2 }}>
        {caption}
      </Text>
      <Modal
        visible={open}
        transparent
        animationType="fade"
        supportedOrientations={['portrait', 'landscape-left', 'landscape-right']}
        onRequestClose={() => setOpen(false)}
      >
        <Pressable
          onPress={() => setOpen(false)}
          accessibilityRole="button"
          accessibilityLabel="Close image"
          style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.85)', alignItems: 'center', justifyContent: 'center', padding: space.s5 }}
        >
          <LightboxClose onPress={() => setOpen(false)} />
          {uri ? <Image source={{ uri }} style={{ width: '100%', height: '80%' }} resizeMode="contain" /> : null}
          {caption ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: 'rgba(255,255,255,0.82)', marginTop: space.s4 }}>
              {caption}
            </Text>
          ) : null}
        </Pressable>
        <ToastHost />
      </Modal>
    </View>
  );
}

function LightboxClose({ onPress }) {
  const insets = useSafeAreaInsets();
  return (
    <SheetClose
      onPress={onPress}
      color="rgba(255,255,255,0.82)"
      hint="Dismisses the image — you can also tap the backdrop"
      style={{ position: 'absolute', top: insets.top + space.s3 + SHEET_CLOSE_BLEED, right: space.s7 }}
    />
  );
}

function parseInline(text, key, theme, opts = {}) {
  const fg = opts.color ?? theme.colors.ink;
  const codeColor = opts.codeColor ?? fg;
  const codeBackground = opts.codeBackground ?? theme.colors.hover;
  const out = [];
  const re = /\*\*([^*]+)\*\*|`([^`]+)`/g;
  let last = 0;
  let m;
  let idx = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push({ key: `${key}-t-${idx++}`, text: text.slice(last, m.index) });
    if (m[1]) out.push({ key: `${key}-b-${idx++}`, text: m[1], bold: true });
    else if (m[2]) out.push({ key: `${key}-c-${idx++}`, text: m[2], code: true });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ key: `${key}-t-${idx++}`, text: text.slice(last) });
  return out.map((seg) =>
    seg.bold ? (
      <Text key={seg.key} style={{ fontFamily: theme.fonts.sans.semibold, color: fg }}>
        {seg.text}
      </Text>
    ) : seg.code ? (
      <Text
        key={seg.key}
        style={{
          ...code(theme.fonts, theme.fontSizes.md),
          backgroundColor: codeBackground,
          color: codeColor,
        }}
      >
        {' '}
        {seg.text}{' '}
      </Text>
    ) : (
      <Text key={seg.key}>{seg.text}</Text>
    ),
  );
}

function CodeBlock({ lang, code: source, theme }) {
  const { colors, fonts, fontSizes } = theme;
  return (
    <View
      style={{
        marginVertical: space.s3,
        borderRadius: radii.surface,
        backgroundColor: colors.hover,
        overflow: 'hidden',
      }}
    >
      <View
        style={{
          paddingHorizontal: space.s4,
          paddingVertical: space.s2,
        }}
      >
        <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>
          {lang || 'text'}
        </Text>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ padding: space.s5 }}>
        <Text style={{ ...code(fonts, fontSizes.md), color: colors.ink, lineHeight: fontSizes.md * lineHeights.normal }}>
          {source}
        </Text>
      </ScrollView>
    </View>
  );
}

function MdTable({ header, rows, theme, inlineOpts }) {
  const { colors, fonts, fontSizes } = theme;
  const cols = header.length;
  // RN has no table auto-layout: fix each column's width from its widest cell so
  // header/rows align, then scroll horizontally instead of compressing.
  const colWidths = Array.from({ length: cols }, (_, j) => {
    const longest = Math.max(
      String(header[j] ?? '').length,
      ...rows.map((r) => String(r[j] ?? '').length),
    );
    return Math.min(200, Math.max(64, longest * 7 + 24));
  });
  const cellBase = { paddingHorizontal: space.s4, paddingVertical: space.s3 };
  return (
    <View
      style={{
        marginVertical: space.s3,
        borderRadius: radii.surface,
        overflow: 'hidden',
      }}
    >
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View>
          <View style={{ flexDirection: 'row', backgroundColor: colors.hover }}>
            {header.map((c, j) => (
              <Text
                key={j}
                style={[cellBase, { width: colWidths[j], fontFamily: fonts.sans.semibold, fontSize: fontSizes.sm, color: colors.ink2 }]}
              >
                {parseInline(c, `th-${j}`, theme, inlineOpts)}
              </Text>
            ))}
          </View>
          {rows.map((row, r) => (
            <View
              key={r}
              style={{
                flexDirection: 'row',
                backgroundColor: colors.bg,
              }}
            >
              {Array.from({ length: cols }).map((_, j) => (
                <Text
                  key={j}
                  style={[cellBase, { width: colWidths[j], fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink, lineHeight: fontSizes.sm * lineHeights.normal }]}
                >
                  {parseInline(row[j] ?? '', `td-${r}-${j}`, theme, inlineOpts)}
                </Text>
              ))}
            </View>
          ))}
        </View>
      </ScrollView>
    </View>
  );
}

export function RichText({ children, color, size, imageProfile, codeColor, codeBackground, accent = null, live = false }) {
  const theme = useTheme();
  const { colors, fonts, fontSizes } = theme;
  const fg = color ?? colors.ink;
  const fz = size ?? fontSizes[typography.chat.size];
  const lh = fz * lineHeights[typography.chat.leading];
  const blocks = useMemo(() => segmentBlocks(children), [children]);
  const inlineOpts = { color: fg, codeColor, codeBackground };
  const shown = useRef(0);
  const itemsShown = useRef(new Map());
  const before = shown.current;
  useEffect(() => {
    shown.current = Math.max(shown.current, blocks.length);
    blocks.forEach((b, i) => {
      if (b.type === 'list') itemsShown.current.set(i, Math.max(itemsShown.current.get(i) ?? 0, b.items.length));
    });
  });

  return (
    <View>
      {blocks.map((b, i) => <StreamFade key={`${b.type}-${i}`} live={live && i >= before}>{renderBlock(b, i)}</StreamFade>)}
    </View>
  );

  function renderBlock(b, i) {
    if (b.type === 'code') {
      const chart = b.lang === 'chart' ? parseChart(b.code) : null;
      if (chart) return <View key={`chart-${i}`} style={{ marginVertical: space.s4 }}><Chart spec={chart} accent={accent} /></View>;
      return <CodeBlock key={`code-${i}`} lang={b.lang} code={b.code} theme={theme} />;
    }
    if (b.type === 'table') return <MdTable key={`tbl-${i}`} header={b.header} rows={b.rows} theme={theme} inlineOpts={inlineOpts} />;
    if (b.type === 'image') return <MarkdownImage key={`img-${i}`} path={b.path} alt={b.alt} note={b.note} profile={imageProfile} theme={theme} />;
    if (b.type === 'space') return <View key={`s-${i}`} style={{ height: 8 }} />;
    if (b.type === 'heading') {
      return (
        <Text
          key={`h-${i}`}
          style={{
            fontFamily: fonts.sans.semibold,
            fontSize: fontSizes.lg,
            lineHeight: fontSizes.lg * lineHeights.cozy,
            color: fg,
            marginTop: space.s6,
            marginBottom: space.s1,
            letterSpacing: -0.16,
          }}
        >
          {parseInline(b.text, `h${i}`, theme, inlineOpts)}
        </Text>
      );
    }
    if (b.type === 'quote') {
      return (
        <View
          key={`q-${i}`}
          style={{
            borderLeftWidth: 3,
            borderLeftColor: fg,
            paddingLeft: space.s4,
            marginVertical: space.s2,
            opacity: 0.85,
          }}
        >
          <Text style={{ color: fg, fontSize: fz, lineHeight: lh, fontFamily: fonts.sans.regular }}>
            {parseInline(b.text, `q${i}`, theme, inlineOpts)}
          </Text>
        </View>
      );
    }
    if (b.type === 'list') {
      const seen = itemsShown.current.get(i) ?? (i < before ? b.items.length : 0);
      return (
        <View key={`l-${i}`} style={{ marginVertical: space.s2, paddingLeft: space.s8, gap: space.s1 }}>
          {b.items.map((item, j) => (
            <StreamFade key={j} live={live && j >= seen}>
              <View style={{ flexDirection: 'row', gap: space.s3 }}>
                <Text style={{ color: fg, fontSize: fz, lineHeight: lh, fontFamily: fonts.sans.regular }}>•</Text>
                <Text style={{ flex: 1, color: fg, fontSize: fz, lineHeight: lh, fontFamily: fonts.sans.regular }}>
                  {parseInline(item, `l${i}-${j}`, theme, inlineOpts)}
                </Text>
              </View>
            </StreamFade>
          ))}
        </View>
      );
    }
    return (
      <Text
        key={`p-${i}`}
        style={{ color: fg, fontSize: fz, lineHeight: lh, fontFamily: fonts.sans.regular }}
      >
        {parseInline(b.text, `p${i}`, theme, inlineOpts)}
      </Text>
    );
  }
}
