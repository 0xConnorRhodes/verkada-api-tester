# Fixtures

profile.jpg is a generated 512x512 JPEG. The profile-photo and face-unlock upload tests use it. It is not a photo of a person. The API rejects a 1x1 JPEG as an invalid profile photo, so keep the fixture at 512x512 or larger. Regenerate it with:

    ffmpeg -f lavfi -i gradients=s=512x512:c0=0x8a6d5a:c1=0x3a4a5a:c2=0xd9c8b8:c3=0x222222 -frames:v 1 fixtures/profile.jpg
