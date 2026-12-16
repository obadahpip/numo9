// Y-01-T02: Expo preset (Hermes, Expo Router). Reanimated/worklets plugin is added by the preset.
module.exports = function (api) {
  api.cache(true);
  return {
    presets: ["babel-preset-expo"],
  };
};
