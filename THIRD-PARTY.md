# Third-party components

This source release documents or integrates the following upstream projects. It does not redistribute their firmware images, dependency bundles, or compiled binaries.

| Component | Source and license reference |
|---|---|
| Muse Gadget SDK | [Upstream SDK and license](https://github.com/facebookincubator/muse-gadget-sdk). Use the upstream Linux installer and SDK terms. |
| Droidian and Halium | [Droidian distribution](https://github.com/droidian) and [Halium project](https://halium.org/). Use the packages and boot image from your own compatible installation. |
| KMSCON | [KMSCON v10.0.4 and COPYING](https://github.com/kmscon/kmscon/blob/v10.0.4/COPYING). The repository includes a small patch against this release. The upstream license also applies to the affected upstream code. |
| libtsm | [libtsm v4.8.0](https://github.com/kmscon/libtsm/tree/v4.8.0). Build from upstream with its license notices intact. |
| Bluebinder, libgbinder, libglibutil | [Bluebinder](https://github.com/mer-hybris/bluebinder), [libgbinder](https://github.com/mer-hybris/libgbinder), and [libglibutil](https://github.com/sailfishos/libglibutil). Keep their respective upstream notices wherever you redistribute these components. |
| Debian, Phoc, GTK, Cairo, PulseAudio, BlueZ and LXC | Obtain through the distribution repositories or the upstream sources named in the tutorial. Read the accompanying package license information. |

The owner of this repository should choose and include a license for the original integration code and documentation before inviting reuse. Public visibility by itself does not supply a license. If adding copied or modified upstream code, review its terms and include the required notices. Keep third-party artwork, vendor firmware, account material, and binary backups outside the source export. The Coco sprite in the public source is drawn programmatically and the original reference image is not included.

## KMSCON DRM patch notice

The patch includes context from KMSCON's `src/video/drm_shared.c`.

```text
Copyright (c) 2011-2013 David Herrmann <dh.herrmann@googlemail.com>

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files
(the "Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be included
in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```
