package fileicons

import (
	"debug/pe"
	"encoding/binary"
	"errors"
	"io"
	"strconv"
	"strings"
)

const maxIconBytes = 512 << 10
const maxIconVariants = 512
const maxResourceEntries = 4096

type choice struct{ size, bits int }

func (c choice) score(target int) int {
	// Prefer the nearest useful square bitmap at or above 32px, and retain alpha.
	penalty := c.size - target
	if penalty < 0 {
		penalty = -penalty + 128
	}
	return 64*penalty + 32 - min(32, c.bits)
}

func numericSize(width, height byte) int {
	w, h := int(width), int(height)
	if w == 0 {
		w = 256
	}
	if h == 0 {
		h = 256
	}
	return max(w, h)
}
func word(b []byte) uint16  { return binary.LittleEndian.Uint16(b) }
func dword(b []byte) uint32 { return binary.LittleEndian.Uint32(b) }

func exactAt(r io.ReaderAt, size int64, off int64, n int) ([]byte, bool) {
	if off < 0 || n < 1 || n > maxIconBytes || off > size || int64(n) > size-off {
		return nil, false
	}
	out := make([]byte, n)
	_, err := r.ReadAt(out, off)
	return out, err == nil
}

// A bounded Windows bitmap or PNG, never encoded SVG or executable code.
func validIconBody(body []byte) bool {
	if len(body) < 16 || len(body) > maxIconBytes {
		return false
	}
	if string(body[:8]) == "\x89PNG\r\n\x1a\n" {
		if len(body) < 24 || string(body[12:16]) != "IHDR" {
			return false
		}
		w, h := binary.BigEndian.Uint32(body[16:]), binary.BigEndian.Uint32(body[20:])
		return w > 0 && w <= 256 && h > 0 && h <= 256
	}
	size := dword(body)
	if size == 12 {
		w, h := word(body[4:]), word(body[6:])
		return w > 0 && w <= 256 && h > 0 && h <= 512
	}
	if size >= 40 && size <= 124 && uint32(len(body)) >= size {
		w, h := int32(dword(body[4:])), int32(dword(body[8:]))
		if h < 0 {
			h = -h
		}
		return w > 0 && w <= 256 && h > 0 && h <= 512
	}
	return false
}

func icoData(r io.ReaderAt, length int64, target int) []byte {
	header, ok := exactAt(r, length, 0, 6)
	if !ok || word(header) != 0 || word(header[2:]) != 1 {
		return nil
	}
	n := int(word(header[4:]))
	if n == 0 || n > maxIconVariants {
		return nil
	}
	table, ok := exactAt(r, length, 6, n*16)
	if !ok {
		return nil
	}
	best := 1 << 30
	var data []byte
	for at := 0; at < len(table); at += 16 {
		item := table[at : at+16]
		c := choice{numericSize(item[0], item[1]), int(word(item[6:]))}
		if c.score(target) >= best {
			continue
		}
		offset, count := int64(dword(item[12:])), int(dword(item[8:]))
		if offset < int64(6+len(table)) {
			continue
		}
		if body, ok := exactAt(r, length, offset, count); ok && validIconBody(body) {
			data, best = body, c.score(target)
		}
	}
	return data
}

type resourceSection struct {
	section *pe.Section
	root    uint32
	span    uint32
}

func (s resourceSection) read(off uint32, n int) ([]byte, bool) {
	if n < 1 || uint64(off)+uint64(n) > uint64(s.span) {
		return nil, false
	}
	return exactAt(s.section.ReaderAt, int64(s.section.Size), int64(s.root)+int64(off), n)
}

type resourceNode struct{ key, pointer uint32 }

func (n resourceNode) dir() bool       { return n.pointer>>31 == 1 }
func (n resourceNode) address() uint32 { return n.pointer & 0x7fffffff }
func (s resourceSection) entries(offset uint32) []resourceNode {
	data, ok := s.read(offset, 16)
	if !ok || offset > 0x7fffffff-16 {
		return nil
	}
	names, ids := int(word(data[12:])), int(word(data[14:]))
	if names+ids > maxResourceEntries {
		return nil
	}
	table, ok := s.read(offset+16, (names+ids)*8)
	if !ok {
		return nil
	}
	out := make([]resourceNode, 0, names+ids)
	for at := 0; at < len(table); at += 8 {
		out = append(out, resourceNode{dword(table[at:]), dword(table[at+4:])})
	}
	return out
}
func (s resourceSection) node(offset uint32, id uint32) (resourceNode, bool) {
	for _, entry := range s.entries(offset) {
		if entry.key == id {
			return entry, true
		}
	}
	return resourceNode{}, false
}
func (s resourceSection) body(n resourceNode) []byte {
	// Resource names contain one bounded table of language variants.
	if !n.dir() {
		return nil
	}
	locale := s.entries(n.address())
	if len(locale) == 0 {
		return nil
	}
	for _, entry := range locale {
		if entry.dir() {
			continue
		}
		index, ok := s.read(entry.address(), 16)
		if !ok {
			continue
		}
		virtual, count := dword(index), int(dword(index[4:]))
		if virtual < s.section.VirtualAddress || count < 1 {
			continue
		}
		if data, ok := exactAt(s.section.ReaderAt, int64(s.section.Size), int64(virtual-s.section.VirtualAddress), count); ok {
			return data
		}
	}
	return nil
}

func peIconData(r io.ReaderAt, index, target int) []byte {
	file, err := pe.NewFile(r)
	if err != nil {
		return nil
	}
	defer file.Close()
	var dir pe.DataDirectory
	switch header := file.OptionalHeader.(type) {
	case *pe.OptionalHeader32:
		if header.NumberOfRvaAndSizes <= 2 {
			return nil
		}
		dir = header.DataDirectory[2]
	case *pe.OptionalHeader64:
		if header.NumberOfRvaAndSizes <= 2 {
			return nil
		}
		dir = header.DataDirectory[2]
	}
	if dir.VirtualAddress == 0 || dir.Size < 16 {
		return nil
	}
	var section resourceSection
	for _, candidate := range file.Sections {
		if dir.VirtualAddress < candidate.VirtualAddress {
			continue
		}
		root := dir.VirtualAddress - candidate.VirtualAddress
		if root >= candidate.Size {
			continue
		}
		section = resourceSection{candidate, root, min(dir.Size, candidate.Size-root)}
		break
	}
	if section.section == nil {
		return nil
	}
	groups, ok := section.node(0, 14) // RT_GROUP_ICON
	if !ok || !groups.dir() {
		return nil
	}
	icons, ok := section.node(0, 3) // RT_ICON
	if !ok || !icons.dir() {
		return nil
	}
	var group resourceNode
	names := section.entries(groups.address())
	if index < 0 {
		if -index > 65535 {
			return nil
		}
		group, ok = section.node(groups.address(), uint32(-index))
		if !ok {
			return nil
		}
	} else {
		if index >= len(names) {
			return nil
		}
		group = names[index]
	}
	data := section.body(group)
	if len(data) < 6 || word(data) != 0 || word(data[2:]) != 1 {
		return nil
	}
	n := int(word(data[4:]))
	if n == 0 || n > maxIconVariants || 6+n*14 > len(data) {
		return nil
	}
	iconNodes := make(map[uint32]resourceNode)
	for _, entry := range section.entries(icons.address()) {
		iconNodes[entry.key] = entry
	}
	best := 1 << 30
	var result []byte
	for at := 6; at < 6+n*14; at += 14 {
		variant := data[at : at+14]
		c := choice{numericSize(variant[0], variant[1]), int(word(variant[6:]))}
		if c.score(target) >= best {
			continue
		}
		icon, ok := iconNodes[uint32(word(variant[12:]))]
		if !ok {
			continue
		}
		if body := section.body(icon); validIconBody(body) && uint32(len(body)) == dword(variant[8:]) {
			result, best = body, c.score(target)
		}
	}
	return result
}

func splitIconLocation(raw string) (string, int, error) {
	location := strings.TrimSpace(raw)
	if location == "" || strings.HasPrefix(location, "@") || strings.Contains(location, "%1") || strings.ContainsRune(location, 0) {
		return "", 0, errors.New("not a static icon location")
	}
	index := 0
	if comma := strings.LastIndexByte(location, ','); comma >= 0 {
		value, err := strconv.ParseInt(strings.TrimSpace(location[comma+1:]), 10, 32)
		if err == nil {
			if value < -65535 || value > 65535 {
				return "", 0, errors.New("icon resource index out of bounds")
			}
			index, location = int(value), strings.TrimSpace(location[:comma])
		} else if !strings.HasSuffix(location, `"`) {
			return "", 0, errors.New("invalid resource index")
		}
	}
	if strings.HasPrefix(location, `"`) && strings.HasSuffix(location, `"`) {
		location = strings.Trim(location, `"`)
	}
	if location == "" || strings.ContainsRune(location, '"') {
		return "", 0, errors.New("invalid resource path")
	}
	return location, index, nil
}
