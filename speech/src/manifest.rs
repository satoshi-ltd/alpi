pub const REVISION: &str = "0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239";

pub struct File {
    pub name: &'static str,
    pub gz_size: u64,
    pub sha256: &'static str,
}

pub struct Model {
    pub file: File,
    pub languages: &'static [&'static str],
}

const fn file(name: &'static str, gz_size: u64, sha256: &'static str) -> File {
    File { name, gz_size, sha256 }
}

pub const VAD: File = file("silero_vad.onnx", 1936861, "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13");
pub const LID: File = file("tinylid.bin", 3877996, "40237963d6012b31ac8a62a3efe887f0a1a1a07ed6dd99bf0b3e48b739029876");

pub const MODELS: &[Model] = &[
    Model { file: file("en-ru-uk.tzf", 33400935, "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53"), languages: &["en", "ru", "uk"] },
    Model { file: file("en-es-it-pt.tzf", 32201841, "7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20"), languages: &["es", "it", "pt"] },
    Model { file: file("fr-de.tzf", 32274593, "bad824503ae2250abab9004e36e863746e540209e01200a2294314e185a6b226"), languages: &["fr", "de"] },
    Model { file: file("uz.tzf", 34192838, "28593eb4d94907077162a508c3953913e25ee1ae7e1c49888812e86e4a955546"), languages: &["uz"] },
    Model { file: file("fa.tzf", 35815690, "88dce8f9af55e337f325834222808017fe5764a35e5a8ac52375b4779808e71f"), languages: &["fa"] },
    Model { file: file("en-km.tzf", 30127841, "3c967ecf85208ef859f8610084df306b844f01a82f072aeda1413f960774d590"), languages: &["km"] },
    Model { file: file("id-ms.tzf", 31307736, "5f4dc3a9a59b4ffbac3dfcef3cbd487c1859cb3967f38c1400e7a85230ae7eac"), languages: &["id", "ms"] },
    Model { file: file("zh.tzf", 37248428, "533cd1ccf30fc6f4e0308dfa81f80f0323bacc51a927c1850a24e7a8e176bb59"), languages: &["zh"] },
    Model { file: file("yue.tzf", 39728127, "8e7cce5aed5c546930259bb7f0eb5073b72194c2a403775b5b30e00c32fec29e"), languages: &["yue"] },
    Model { file: file("tr-az.tzf", 31313496, "8c24de3262e4615cb0734a32be7ebf9e48eaddf60d9a9bfd4f95d16bb0691a78"), languages: &["tr", "az"] },
    Model { file: file("hi-mr-ur.tzf", 31845582, "e3e961db0dfb0fc7508b70015280a1e7aae97d5a458840ca08b7d475e59a94ed"), languages: &["hi", "mr", "ur"] },
    Model { file: file("pl-cs-sk.tzf", 31813763, "66ecf9a7b787e9dc77e8b1eb56357e38f309101ea8c531825b34961f8da891fd"), languages: &["pl", "cs", "sk"] },
    Model { file: file("bg-sr-hr-bs-sl-mk.tzf", 36792910, "5a0818f88129b4ca15a6e5684901329a056661d9b8b8025d69ac8bb242d9d189"), languages: &["bg", "sr", "hr", "bs", "sl", "mk"] },
    Model { file: file("ko.tzf", 37771646, "90628502ceb88b0d06f7d47a0d01f2a2c5be7ff5df940050c8a58837396a24f0"), languages: &["ko"] },
    Model { file: file("vi.tzf", 36794068, "57435cb0ccc03aabd571b15fe550dcb5474f7abc75d4e7f541aaa7d5cf6d25fe"), languages: &["vi"] },
    Model { file: file("nl-sv-no-da-is-af.tzf", 38278216, "f3953e13b986071c11fc333ae6d9ca973fc0a67e9364fb5203e4ac7082e8d234"), languages: &["nl", "sv", "no", "da", "is", "af"] },
    Model { file: file("ja.tzf", 38764152, "a45ae9ceefd835f445129186d305162ee40a2c7603b2c8bd762e4a51cbb303d7"), languages: &["ja"] },
    Model { file: file("he.tzf", 37799563, "dcda824d137c690816796803af6dfccaab82beb3a1d9387e446803b12aa2d365"), languages: &["he"] },
    Model { file: file("kk-ky.tzf", 37766858, "9af0bc3bb49824d7c5e02a9f81118b19d5d8984af75479a8ab18e8e0ccc7bd12"), languages: &["kk", "ky"] },
    Model { file: file("gu-bn-pa-si-or-as.tzf", 38290793, "5199fb8981ed019731d7baa1b078043607814b9c10ee76f0ef741a4583d9c83d"), languages: &["gu", "bn", "pa", "si", "or", "as"] },
    Model { file: file("ta-te-kn-ml.tzf", 38749394, "650a602c38c3472f0edc7aed79419fa059dc1b8887dc2e49e2333503add04853"), languages: &["ta", "te", "kn", "ml"] },
    Model { file: file("hu-fi-et.tzf", 37774766, "1a9748a89206e1dd0d34111d36e9c26e6ce81118da9258287601adcaaebca353"), languages: &["hu", "fi", "et"] },
    Model { file: file("ro-sq.tzf", 36809390, "3ded1e7a2330cf38ebabbf1521d90f91ab6f3c32fbf01be009910fc190546d91"), languages: &["ro", "sq"] },
    Model { file: file("el.tzf", 35845004, "d3f8672c1908d2bcc34c92ee33b32ea89deea0c0e94559b923d5b4a7f3cc2361"), languages: &["el"] },
    Model { file: file("ka-hy.tzf", 36813389, "28977ea8f4dae34968e1bc8f717dc8c34773fdbad97e5991c4fa369e22e5d73b"), languages: &["ka", "hy"] },
    Model { file: file("lt-lv.tzf", 36807639, "908d833e27a77289c20ff114b9567e45836d33eb7b79af037df649906b7d6991"), languages: &["lt", "lv"] },
    Model { file: file("ku.tzf", 36787158, "142e1985f19571e75761fecd7d40d27d67f6c21090e4245cdebbb28205b08ae8"), languages: &["ku"] },
    Model { file: file("tt-ba.tzf", 37754681, "3417ec872ce7cd9fff0935534a01d788d05b66d5c3e1b6c84f2b46d020442052"), languages: &["tt", "ba"] },
    Model { file: file("mn.tzf", 36715471, "4ad0c074a4996f2e7de27a96504b5967fb53dc218b1c701c7c7b34d87f50f295"), languages: &["mn"] },
    Model { file: file("tg.tzf", 36742394, "362f72d70df36b7c7dfeb78b440165d2c3035468dcb39eed0997aa371ebe2f69"), languages: &["tg"] },
    Model { file: file("ar.tzf", 31288180, "ab77dcb6a17fd2b4b0d0ecf1534f6b1147ab28dbabcd6e5a4c4340bdd5eeb4e3"), languages: &["ar"] },
    Model { file: file("be.tzf", 36771925, "550c75a2e67f7d9a8f9a294a30d174ea3d4e6823035ce7905581f034c406f744"), languages: &["be"] },
    Model { file: file("am.tzf", 36730123, "51a75b6df8bdc1b1d220015c5a9849499dfe63b8e1c59b7e9d4fa5777f6bb827"), languages: &["am"] },
    Model { file: file("my.tzf", 35838550, "d0deec7b8c745e5f66424c3b98e745d300b0c5f881372a040216dfcbdffda7ce"), languages: &["my"] },
    Model { file: file("th-lo.tzf", 36804870, "0293cfe94a3a344c308365e348570427d6436f7bcc737da961d69eedc4c2b7d8"), languages: &["th", "lo"] },
    Model { file: file("tk.tzf", 36778359, "17c8a03f92f6a80f3d20536fea81b685b8fe801f7b2226c767cf0f27fb27c967"), languages: &["tk"] },
];
