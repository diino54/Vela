// Static HDR scene for validating backdrop blur, not a benchmark.
// Renders to a headless Vulkan surface, so nothing appears on the desktop, and
// reads the presented images (scene and HUD) back as exact half-float or
// 10-bit values, which a screenshot cannot represent.
//
// Usage: blur_checker_hdr {hdr10|scrgb|sdr10|hdr10-pass|scrgb-pass|lines}
// "lines" replaces the checkerboard with bright 1 px lines every 8 px, whose
// position within a 4 px cell differs left and right of x = 360.
// Each line on stdin is a path: the next presented frame is written there as
// width * height RGBA floats. End of input exits.
#include <poll.h>
#include <unistd.h>
#include <vulkan/vulkan.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

#define CHECK(x)                                                     \
    do {                                                             \
        const VkResult r = (x);                                      \
        if (r != VK_SUCCESS) {                                       \
            std::fprintf(stderr, "%s: %d\n", #x, int(r));            \
            std::exit(1);                                            \
        }                                                            \
    } while (0)

constexpr uint32_t WIDTH = 800, HEIGHT = 450, CELL = 8;

struct Mode {
    const char* name;
    VkFormat format;
    VkColorSpaceKHR space;
    // Checkerboard and flat stripe, in the values stored in the swapchain.
    float dark[3], bright[3], flat[3];
};

static const Mode MODES[] = {
    // PQ code values: 0.75 is about 1000 nits.
    {"hdr10", VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_COLOR_SPACE_HDR10_ST2084_EXT,
     {.15f, .15f, .15f}, {.75f, .75f, .75f}, {.6f, .4f, .3f}},
    // Linear, 1.0 is 80 nits; the negative blue lies outside the sRGB gamut.
    {"scrgb", VK_FORMAT_R16G16B16A16_SFLOAT, VK_COLOR_SPACE_EXTENDED_SRGB_LINEAR_EXT,
     {.05f, .05f, .05f}, {12.5f, 12.5f, 12.5f}, {6.f, 1.f, -.25f}},
    // The same content as Wine's Wayland driver presents it.
    {"hdr10-pass", VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_COLOR_SPACE_PASS_THROUGH_EXT,
     {.15f, .15f, .15f}, {.75f, .75f, .75f}, {.6f, .4f, .3f}},
    {"scrgb-pass", VK_FORMAT_R16G16B16A16_SFLOAT, VK_COLOR_SPACE_PASS_THROUGH_EXT,
     {.05f, .05f, .05f}, {12.5f, 12.5f, 12.5f}, {6.f, 1.f, -.25f}},
    {"sdr10", VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_COLOR_SPACE_SRGB_NONLINEAR_KHR,
     {.15f, .15f, .15f}, {.75f, .75f, .75f}, {.6f, .4f, .3f}},
    {"lines", VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_COLOR_SPACE_SRGB_NONLINEAR_KHR,
     {.15f, .15f, .15f}, {.75f, .75f, .75f}, {.6f, .4f, .3f}},
};

static float half_to_float(uint16_t h)
{
    const int exponent = (h >> 10) & 31, mantissa = h & 1023;
    const float sign = h & 0x8000 ? -1.f : 1.f;
    if (exponent == 31) return mantissa ? NAN : sign * INFINITY;
    return sign * (exponent ? std::ldexp(1024.f + mantissa, exponent - 25) : std::ldexp(float(mantissa), -24));
}

static void write_frame(const std::string& path, const void* data, VkFormat format)
{
    std::vector<float> out;
    out.reserve(WIDTH * HEIGHT * 4);
    for (size_t i = 0; i < size_t(WIDTH) * HEIGHT; ++i) {
        if (format == VK_FORMAT_R16G16B16A16_SFLOAT) {
            for (int c = 0; c < 4; ++c) out.push_back(half_to_float(static_cast<const uint16_t*>(data)[i * 4 + c]));
        } else {
            const uint32_t p = static_cast<const uint32_t*>(data)[i];
            for (int c = 0; c < 3; ++c) out.push_back(((p >> (10 * c)) & 1023) / 1023.f);
            out.push_back((p >> 30) / 3.f);
        }
    }
    const std::string temporary = path + ".part";
    FILE* file = std::fopen(temporary.c_str(), "wb");
    if (!file || std::fwrite(out.data(), sizeof(float), out.size(), file) != out.size()) std::exit(1);
    std::fclose(file);
    std::rename(temporary.c_str(), path.c_str());
}

static void clear_rects(VkCommandBuffer command, const float* rgb, const std::vector<VkClearRect>& rects)
{
    VkClearAttachment clear{};
    clear.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    std::copy(rgb, rgb + 3, clear.clearValue.color.float32);
    clear.clearValue.color.float32[3] = 1;
    vkCmdClearAttachments(command, 1, &clear, rects.size(), rects.data());
}

int main(int argc, char** argv)
{
    const Mode* mode = nullptr;
    for (const auto& candidate : MODES)
        if (argc == 2 && !std::strcmp(argv[1], candidate.name)) mode = &candidate;
    if (!mode) return 2;

    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName = "Vela HDR Blur Checker";
    app.apiVersion = VK_API_VERSION_1_1;
    const char* extensions[] = {VK_KHR_SURFACE_EXTENSION_NAME, VK_EXT_HEADLESS_SURFACE_EXTENSION_NAME,
                                VK_EXT_SWAPCHAIN_COLOR_SPACE_EXTENSION_NAME};
    VkInstanceCreateInfo instance_info{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    instance_info.pApplicationInfo = &app;
    instance_info.enabledExtensionCount = 3;
    instance_info.ppEnabledExtensionNames = extensions;
    VkInstance instance;
    CHECK(vkCreateInstance(&instance_info, nullptr, &instance));
    const auto create_surface = reinterpret_cast<PFN_vkCreateHeadlessSurfaceEXT>(
        vkGetInstanceProcAddr(instance, "vkCreateHeadlessSurfaceEXT"));
    VkHeadlessSurfaceCreateInfoEXT surface_info{VK_STRUCTURE_TYPE_HEADLESS_SURFACE_CREATE_INFO_EXT};
    VkSurfaceKHR surface;
    CHECK(create_surface(instance, &surface_info, nullptr, &surface));

    uint32_t count = 0;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, nullptr));
    std::vector<VkPhysicalDevice> devices(count);
    CHECK(vkEnumeratePhysicalDevices(instance, &count, devices.data()));
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    uint32_t family = 0;
    for (auto candidate : devices) {
        uint32_t n = 0;
        vkGetPhysicalDeviceQueueFamilyProperties(candidate, &n, nullptr);
        std::vector<VkQueueFamilyProperties> families(n);
        vkGetPhysicalDeviceQueueFamilyProperties(candidate, &n, families.data());
        for (uint32_t i = 0; i < n && !physical; ++i) {
            VkBool32 present = 0;
            vkGetPhysicalDeviceSurfaceSupportKHR(candidate, i, surface, &present);
            if (present && (families[i].queueFlags & VK_QUEUE_GRAPHICS_BIT)) physical = candidate, family = i;
        }
        if (physical) break;
    }
    if (!physical) return 3;

    CHECK(vkGetPhysicalDeviceSurfaceFormatsKHR(physical, surface, &count, nullptr));
    std::vector<VkSurfaceFormatKHR> formats(count);
    CHECK(vkGetPhysicalDeviceSurfaceFormatsKHR(physical, surface, &count, formats.data()));
    const bool listed = std::any_of(formats.begin(), formats.end(), [&](const VkSurfaceFormatKHR& f) {
        return f.format == mode->format && f.colorSpace == mode->space;
    });
    std::fprintf(stderr, "Checker swapchain format=%d colorspace=%d listed=%d\n", int(mode->format),
                 int(mode->space), int(listed));

    const float priority = 1;
    VkDeviceQueueCreateInfo queue_info{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    queue_info.queueFamilyIndex = family;
    queue_info.queueCount = 1;
    queue_info.pQueuePriorities = &priority;
    const char* swapchain_extension = VK_KHR_SWAPCHAIN_EXTENSION_NAME;
    VkDeviceCreateInfo device_info{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    device_info.queueCreateInfoCount = 1;
    device_info.pQueueCreateInfos = &queue_info;
    device_info.enabledExtensionCount = 1;
    device_info.ppEnabledExtensionNames = &swapchain_extension;
    VkDevice device;
    CHECK(vkCreateDevice(physical, &device_info, nullptr, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, family, 0, &queue);

    VkSurfaceCapabilitiesKHR caps;
    CHECK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(physical, surface, &caps));
    VkSwapchainCreateInfoKHR swap_info{VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
    swap_info.surface = surface;
    swap_info.minImageCount = std::max(caps.minImageCount, 2u);
    swap_info.imageFormat = mode->format;
    swap_info.imageColorSpace = mode->space;
    swap_info.imageExtent = {WIDTH, HEIGHT};
    swap_info.imageArrayLayers = 1;
    swap_info.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
    swap_info.preTransform = caps.currentTransform;
    swap_info.compositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
    swap_info.presentMode = VK_PRESENT_MODE_FIFO_KHR;
    swap_info.clipped = VK_TRUE;
    VkSwapchainKHR swapchain;
    CHECK(vkCreateSwapchainKHR(device, &swap_info, nullptr, &swapchain));
    CHECK(vkGetSwapchainImagesKHR(device, swapchain, &count, nullptr));
    std::vector<VkImage> images(count);
    CHECK(vkGetSwapchainImagesKHR(device, swapchain, &count, images.data()));

    VkAttachmentDescription attachment{};
    attachment.format = mode->format;
    attachment.samples = VK_SAMPLE_COUNT_1_BIT;
    attachment.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    attachment.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    attachment.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    attachment.finalLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
    VkAttachmentReference reference{0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription subpass{};
    subpass.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    subpass.colorAttachmentCount = 1;
    subpass.pColorAttachments = &reference;
    VkSubpassDependency dependency{};
    dependency.srcSubpass = VK_SUBPASS_EXTERNAL;
    dependency.srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT;
    dependency.dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    dependency.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    VkRenderPassCreateInfo pass_info{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
    pass_info.attachmentCount = 1;
    pass_info.pAttachments = &attachment;
    pass_info.subpassCount = 1;
    pass_info.pSubpasses = &subpass;
    pass_info.dependencyCount = 1;
    pass_info.pDependencies = &dependency;
    VkRenderPass pass;
    CHECK(vkCreateRenderPass(device, &pass_info, nullptr, &pass));
    std::vector<VkImageView> views(count);
    std::vector<VkFramebuffer> framebuffers(count);
    for (uint32_t i = 0; i < count; ++i) {
        VkImageViewCreateInfo view{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        view.image = images[i];
        view.viewType = VK_IMAGE_VIEW_TYPE_2D;
        view.format = mode->format;
        view.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        CHECK(vkCreateImageView(device, &view, nullptr, &views[i]));
        VkFramebufferCreateInfo framebuffer{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
        framebuffer.renderPass = pass;
        framebuffer.attachmentCount = 1;
        framebuffer.pAttachments = &views[i];
        framebuffer.width = WIDTH;
        framebuffer.height = HEIGHT;
        framebuffer.layers = 1;
        CHECK(vkCreateFramebuffer(device, &framebuffer, nullptr, &framebuffers[i]));
    }

    VkBufferCreateInfo buffer_info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    buffer_info.size = VkDeviceSize(WIDTH) * HEIGHT * 8;
    buffer_info.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    VkBuffer buffer;
    CHECK(vkCreateBuffer(device, &buffer_info, nullptr, &buffer));
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(device, buffer, &requirements);
    VkPhysicalDeviceMemoryProperties memory_properties;
    vkGetPhysicalDeviceMemoryProperties(physical, &memory_properties);
    const VkMemoryPropertyFlags wanted = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    VkMemoryAllocateInfo memory_info{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    memory_info.allocationSize = requirements.size;
    for (uint32_t i = 0; i < memory_properties.memoryTypeCount; ++i)
        if ((requirements.memoryTypeBits >> i & 1) &&
            (memory_properties.memoryTypes[i].propertyFlags & wanted) == wanted) {
            memory_info.memoryTypeIndex = i;
            break;
        }
    VkDeviceMemory memory;
    CHECK(vkAllocateMemory(device, &memory_info, nullptr, &memory));
    CHECK(vkBindBufferMemory(device, buffer, memory, 0));
    void* mapped;
    CHECK(vkMapMemory(device, memory, 0, VK_WHOLE_SIZE, 0, &mapped));

    VkCommandPoolCreateInfo pool_info{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    pool_info.queueFamilyIndex = family;
    pool_info.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(device, &pool_info, nullptr, &pool));
    VkCommandBufferAllocateInfo allocate{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    allocate.commandPool = pool;
    allocate.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    allocate.commandBufferCount = 1;
    VkCommandBuffer command;
    CHECK(vkAllocateCommandBuffers(device, &allocate, &command));
    VkSemaphoreCreateInfo semaphore_info{VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkSemaphore acquired, complete;
    CHECK(vkCreateSemaphore(device, &semaphore_info, nullptr, &acquired));
    CHECK(vkCreateSemaphore(device, &semaphore_info, nullptr, &complete));

    std::vector<VkClearRect> cells[2];
    for (uint32_t y = 0; y < HEIGHT; y += CELL)
        for (uint32_t x = 0; x < WIDTH; x += CELL)
            cells[(x / CELL + y / CELL) & 1].push_back(
                {{{int32_t(x), int32_t(y)}, {std::min(CELL, WIDTH - x), std::min(CELL, HEIGHT - y)}}, 0, 1});
    const bool lines = !std::strcmp(mode->name, "lines");
    if (lines) {
        cells[0] = {{{{0, 0}, {WIDTH, HEIGHT}}, 0, 1}};
        cells[1].clear();
        for (uint32_t x = 0; x < WIDTH; x += 8)
            cells[1].push_back({{{int32_t(x < 360 ? x : x + 2), 0}, {1, HEIGHT}}, 0, 1});
    }
    const std::vector<VkClearRect> stripe{{{{360, 0}, {240, HEIGHT}}, 0, 1}};

    std::vector<bool> presented(count);
    std::string request;
    for (;;) {
        pollfd input{STDIN_FILENO, POLLIN, 0};
        if (request.empty() && poll(&input, 1, 0) > 0 && !std::getline(std::cin, request)) break;
        uint32_t index;
        CHECK(vkAcquireNextImageKHR(device, swapchain, UINT64_MAX, acquired, VK_NULL_HANDLE, &index));
        CHECK(vkResetCommandBuffer(command, 0));
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        CHECK(vkBeginCommandBuffer(command, &begin));
        // This image still holds its last presented frame, HUD included.
        const bool copy = !request.empty() && presented[index];
        if (copy) {
            VkImageMemoryBarrier barrier{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
            barrier.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
            barrier.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
            barrier.oldLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
            barrier.newLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
            barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            barrier.image = images[index];
            barrier.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
            vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0,
                                 nullptr, 0, nullptr, 1, &barrier);
            VkBufferImageCopy region{};
            region.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
            region.imageExtent = {WIDTH, HEIGHT, 1};
            vkCmdCopyImageToBuffer(command, images[index], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, buffer, 1, &region);
        }
        VkClearValue clear{};
        VkRenderPassBeginInfo render{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
        render.renderPass = pass;
        render.framebuffer = framebuffers[index];
        render.renderArea.extent = {WIDTH, HEIGHT};
        render.clearValueCount = 1;
        render.pClearValues = &clear;
        vkCmdBeginRenderPass(command, &render, VK_SUBPASS_CONTENTS_INLINE);
        clear_rects(command, mode->dark, cells[0]);
        clear_rects(command, mode->bright, cells[1]);
        if (!lines) clear_rects(command, mode->flat, stripe);
        vkCmdEndRenderPass(command);
        CHECK(vkEndCommandBuffer(command));
        const VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.waitSemaphoreCount = 1;
        submit.pWaitSemaphores = &acquired;
        submit.pWaitDstStageMask = &stage;
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command;
        submit.signalSemaphoreCount = 1;
        submit.pSignalSemaphores = &complete;
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        VkPresentInfoKHR present{VK_STRUCTURE_TYPE_PRESENT_INFO_KHR};
        present.waitSemaphoreCount = 1;
        present.pWaitSemaphores = &complete;
        present.swapchainCount = 1;
        present.pSwapchains = &swapchain;
        present.pImageIndices = &index;
        CHECK(vkQueuePresentKHR(queue, &present));
        CHECK(vkQueueWaitIdle(queue));
        presented[index] = true;
        if (copy) {
            write_frame(request, mapped, mode->format);
            request.clear();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(8));
    }

    vkDeviceWaitIdle(device);
    vkDestroySemaphore(device, acquired, nullptr);
    vkDestroySemaphore(device, complete, nullptr);
    vkDestroyCommandPool(device, pool, nullptr);
    vkDestroyBuffer(device, buffer, nullptr);
    vkFreeMemory(device, memory, nullptr);
    for (uint32_t i = 0; i < count; ++i) {
        vkDestroyFramebuffer(device, framebuffers[i], nullptr);
        vkDestroyImageView(device, views[i], nullptr);
    }
    vkDestroyRenderPass(device, pass, nullptr);
    vkDestroySwapchainKHR(device, swapchain, nullptr);
    vkDestroyDevice(device, nullptr);
    vkDestroySurfaceKHR(instance, surface, nullptr);
    vkDestroyInstance(instance, nullptr);
    return 0;
}
