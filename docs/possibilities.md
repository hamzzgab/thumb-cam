# What this camera can do

**Much more than it does now, but there is no sign of built-in wireless.** The firmware names its chip as **AX3295B**. People have run DOOM and a music player on related cameras.

| Status | What |
|---|---|
| On the camera (v11) | New look, nine filters, 25 pictures a second in dim light, screen dimming |
| On the camera, from the SD card | Photo Booth, Boomerang, Time-lapse, Surprise Filter |
| Needs a camera test | Webcam picture, brighter photos, voice notes, games |
| Doubtful | Smile detection: the live picture is probably tiny |

**Language:** C suits bigger features. [Two](https://github.com/matu6968/Action_Digital_Kids_Camera_DOOM) [projects](https://github.com/harukaappscreate/actioncam-pyxel-mml) share compilers for this chip family, which we have not tried. We found no ready Rust support.

**Speed:** probably 144 MHz, with JPEG hardware. Smaller pictures and fewer card reads will help more than a new language.

**Ports:** USB works as a disk. The firmware also has code for controlling USB devices, but nothing seems to use it.

**Wireless transfer:** a Wi-Fi SD adapter is the only simple idea. The [maker lists 32 GB at most](http://www.ezshare.com.cn/bgw032052/english/product.asp?Category_id=8), and its full-size shape will not fit a microSD slot. USB is the better choice.

**Running code from the SD card works.** New Fun items need only a new file on the card, not a camera update.

**Still unknown:** free memory, microphone quality and hidden pins. Only a photo of the circuit board can settle the pins, and opening the case could damage it.
