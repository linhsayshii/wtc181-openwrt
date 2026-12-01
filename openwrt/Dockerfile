FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV FORCE_UNSAFE_CONFIGURE=1

RUN apt-get update && apt-get install -y \
    build-essential clang flex bison g++ gawk \
    gettext git libncurses-dev libssl-dev \
    python3-distutils python3-setuptools rsync swig unzip zlib1g-dev file wget \
    xsltproc libxml-parser-perl python3-dev libelf-dev \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m builder
USER builder
WORKDIR /home/builder

RUN git clone --depth 1 --branch v23.05.5 https://github.com/openwrt/openwrt.git

WORKDIR /home/builder/openwrt
RUN ./scripts/feeds update -a && ./scripts/feeds install -a

CMD ["/bin/bash"]
