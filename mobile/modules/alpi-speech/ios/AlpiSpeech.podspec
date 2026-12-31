Pod::Spec.new do |s|
  s.name = 'AlpiSpeech'
  s.version = '1.0.0'
  s.summary = 'On-device dictation for Alpi'
  s.license = 'BUSL-1.1'
  s.author = 'Satoshi Ltd.'
  s.homepage = 'https://alpi-agent.com'
  s.platforms = { :ios => '15.1' }
  s.swift_version = '5.9'
  s.source = { git: '' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.source_files = '*.swift'
  s.vendored_frameworks = 'AlpiSpeechCore.xcframework'
  s.resource_bundles = { 'AlpiSpeechModels' => ['models/*'] }
  s.frameworks = 'AVFoundation'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end
