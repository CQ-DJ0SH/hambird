#!/bin/sh
# Builds the Android app without the update check, signs it and publishes it in the F-Droid
# repository at https://hambird.de/fdroid/repo.
#
# Run from the root of the repository. The folder fdroid-repo/ holds the key of the repository and
# is not part of git: without it a new repository with a new fingerprint would be created, and
# everybody who has added the old one would have to add it again.
#
#   APK_KEYSTORE   keystore that signs the APK (default: ~/.android/debug.keystore, the key of the
#                  APK on GitHub, so that either build updates the other)
#   APK_KEY_ALIAS  its alias (default: androiddebugkey)
#   APK_KEY_PASS   its password (default: android)
#   FDROID_TARGET  where rsync puts the repository (default: root@cell-mail.de:/home/hambird/html/fdroid/repo/)
set -eu

: "${ANDROID_HOME:?set ANDROID_HOME to the Android SDK}"
BUILD_TOOLS=$(ls -d "$ANDROID_HOME"/build-tools/* | tail -1)
ROOT=$(pwd)
REPO="$ROOT/fdroid-repo"
[ -f "$REPO/config.yml" ] || { echo "fdroid-repo/config.yml is missing: run 'fdroid init' there first" >&2; exit 1; }

CODE=$(sed -n 's/.*versionCode = \([0-9]*\).*/\1/p' app/android/app/build.gradle.kts)
NAME=$(sed -n 's/.*versionName = "\(.*\)".*/\1/p' app/android/app/build.gradle.kts)
APK="$REPO/repo/de.hambird.app_$CODE.apk"

(cd app/android && ./gradlew -q -Pfdroid clean assembleRelease)
"$BUILD_TOOLS/zipalign" -f -p 4 app/android/app/build/outputs/apk/release/app-release-unsigned.apk "$APK"
"$BUILD_TOOLS/apksigner" sign --ks "${APK_KEYSTORE:-$HOME/.android/debug.keystore}" \
    --ks-key-alias "${APK_KEY_ALIAS:-androiddebugkey}" --ks-pass "pass:${APK_KEY_PASS:-android}" "$APK"
rm -f "$APK.idsig"

# the texts and pictures of the catalogue are the ones kept for F-Droid in this repository
rm -rf "$REPO/metadata/de.hambird.app"
mkdir -p "$REPO/metadata/de.hambird.app"
cp -R fastlane/metadata/android/. "$REPO/metadata/de.hambird.app/"
sed -e '/^RepoType:/,/^AutoUpdateMode:/d' -e '/^UpdateCheckMode:/d' \
    -e "s/^CurrentVersion:.*/CurrentVersion: $NAME/" -e "s/^CurrentVersionCode:.*/CurrentVersionCode: $CODE/" \
    app/fdroid/de.hambird.app.yml > "$REPO/metadata/de.hambird.app.yml"

(cd "$REPO" && fdroid update)
rsync -a --delete "$REPO/repo/" "${FDROID_TARGET:-root@cell-mail.de:/home/hambird/html/fdroid/repo/}"
echo "Published $NAME ($CODE)."
