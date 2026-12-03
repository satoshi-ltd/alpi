import { useEffect, useState } from 'react';
import { Image, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import * as FileSystem from 'expo-file-system/legacy';
import * as Sharing from 'expo-sharing';

import { Icon } from '../../components/Icon';
import { Spinner } from '../../components/Spinner';
import { useToast } from '../../components/Toast';
import { useEndpoint } from '../../lib/EndpointContext';
import { useTheme } from '../../theme/ThemeContext';
import { radii, space } from '../../theme/tokens';
import { fileKind, fileTypeLabel, fmtSize, shouldFetchPreview } from '../../lib/fileKind';
import { useCachedImage } from '../../hooks/useCachedImage';
import { FETCH_TIMEOUT_MS } from '../../lib/attachments';
import { toastFailed } from '../../../../common/toastSpec.mjs';

const ICON = { code: 'file-code', text: 'file-text', file: 'file', image: 'file' };
const BOX = 32;
const MESSAGE_MAX = 4;

async function shareAttachment(call, profile, a, toast) {
  try {
    const r = await call('host.attachments.fetch', { profile, path: a.path }, { timeoutMs: FETCH_TIMEOUT_MS });
    if (!r?.data_base64) throw new Error('empty response');
    const safe = String(a.name || 'file').replace(/[^A-Za-z0-9._-]+/g, '_');
    const uri = (FileSystem.cacheDirectory || '') + safe;
    await FileSystem.writeAsStringAsync(uri, r.data_base64, { encoding: FileSystem.EncodingType.Base64 });
    if (await Sharing.isAvailableAsync()) {
      await Sharing.shareAsync(uri, { mimeType: r.mime || a.mime, dialogTitle: a.name });
    }
  } catch (e) {
    toast(toastFailed('Couldn’t open the file', e?.message || e, { action: 'Retry', onAction: () => shareAttachment(call, profile, a, toast) }));
  }
}

function FetchedImage({ path, profile, name, colors, fonts }) {
  const { call, endpoint } = useEndpoint();
  const { uri, err } = useCachedImage(call, endpoint, profile, path);
  const [aspect, setAspect] = useState(16 / 9);
  useEffect(() => { if (uri) Image.getSize(uri, (w, h) => h && setAspect(w / h), () => {}); }, [uri]);
  if (!uri) {
    return (
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3, padding: space.s3, borderRadius: radii.surface, backgroundColor: colors.hover }}>
        {err ? <Icon name="file" size="md" color={colors.ink3} /> : <Spinner color={colors.ink3} />}
        <Text numberOfLines={2} style={{ flexShrink: 1, fontFamily: fonts.sans.regular, color: colors.ink3 }}>
          {name}{err ? `  ·  ${err}` : ''}
        </Text>
      </View>
    );
  }
  return (
    <Image
      source={{ uri }}
      style={{ width: '100%', aspectRatio: aspect, borderRadius: radii.surface, backgroundColor: colors.hover }}
      resizeMode="cover"
      accessibilityLabel={name}
    />
  );
}

function Glyph({ kind, localUri, name, colors }) {
  if (kind === 'image' && localUri) {
    return <Image source={{ uri: localUri }} style={{ width: BOX, height: BOX, borderRadius: radii.control }} accessibilityLabel={name} />;
  }
  return (
    <View style={{ width: BOX, height: BOX, borderRadius: radii.control, backgroundColor: colors.hover, alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={ICON[kind] || 'file'} size="md" color={colors.ink3} />
    </View>
  );
}

const REMOVE_SLOP = 15;

export function AttachmentCards({ items, onRemove, variant = 'composer', profile }) {
  const { colors, fonts, fontSizes } = useTheme();
  const { call } = useEndpoint();
  const toast = useToast();
  if (!items?.length) return null;
  const message = variant === 'message';
  const shown = message ? items.slice(0, MESSAGE_MAX) : items;
  const hidden = items.length - shown.length;
  return (
    <View
      style={
        message
          ? { gap: space.s2, width: '82%' }
          : { flexDirection: 'row', flexWrap: 'wrap', gap: space.s3 }
      }
    >
      {shown.map((a, i) => {
        const kind = fileKind(a.name, a.mime);
        if (shouldFetchPreview(a, { message, profile })) {
          return (
            <FetchedImage key={a.path || a.name || i} path={a.path} profile={profile} name={a.name} colors={colors} fonts={fonts} />
          );
        }
        const subtitle = message
          ? `${fileTypeLabel(a.name, a.mime)} · ${fmtSize(a.size)}`
          : fmtSize(a.size);
        const clickable = message && !!a.path;
        const CardComp = clickable ? Pressable : View;
        const cardProps = clickable
          ? { onPress: () => shareAttachment(call, profile, a, toast), accessibilityRole: 'button', accessibilityLabel: `Open ${a.name}` }
          : {};
        return (
          <CardComp
            key={a.path || a.name || i}
            {...cardProps}
            style={{
              flexDirection: 'row', alignItems: 'center', gap: space.s3,
              paddingVertical: space.s2, paddingHorizontal: space.s4,
              borderRadius: radii.control,
              backgroundColor: message ? colors.hover : colors.bgPane,
              maxWidth: message ? undefined : 240,
              flexGrow: message ? 1 : 0,
            }}
          >
            <Glyph kind={kind} localUri={a.localUri} name={a.name} colors={colors} />
            <View style={{ flexShrink: 1, flexGrow: 1 }}>
              <Text numberOfLines={1} style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink }}>{a.name}</Text>
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>{subtitle}</Text>
            </View>
            {!message && onRemove ? (
              <Pressable onPress={() => onRemove(i)} hitSlop={REMOVE_SLOP} accessibilityRole="button" accessibilityLabel={`Remove ${a.name}`}>
                <Icon name="x" size="xs" color={colors.ink3} />
              </Pressable>
            ) : null}
          </CardComp>
        );
      })}
      {hidden > 0 ? (
        <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3, paddingHorizontal: space.s2 }}>
          +{hidden} more file{hidden > 1 ? 's' : ''}
        </Text>
      ) : null}
    </View>
  );
}
